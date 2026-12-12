"""Responses adapter tested exclusively with injected clients/transports."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import traceback
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx
import openai as sdk
from openai.types.responses import Response
from pydantic import BaseModel, ConfigDict

from scripts.demo_workflow import make_demo_workflow
from scripts.smoke_openai import main as smoke_main
from studioflow_ai.models import ResearchBrief, ScriptFactCheckReport, VideoScript
from studioflow_ai.providers import (
    AuthenticationError, BudgetExceededError, GenerationRequest, InsufficientQuotaError,
    InvalidResponseError, MockAIProvider, ModelPricing, OpenAIModelPolicy, OpenAIProvider, OpenAISettings,
    ProviderConfigurationError, ProviderConnectionError, ProviderError, ProviderServiceError,
    ProviderTimeoutError, RateLimitError, RequestRejectedError, SpendingLedger, TERRA_PRICING,
    parse_structured_response,
)
from studioflow_ai.providers.openai_schema import structured_output_schema
from studioflow_ai.workflows import ContentWorkflow


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = "PRIVATE-CREDENTIAL-PROMPT-RESPONSE"


class Output(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str


def api_response(content='{"message":"OK"}', *, usage=True, status="completed", **updates):
    data = {
        "id": "resp_offline_test", "object": "response", "created_at": 1,
        "model": "gpt-6.1-terra", "status": status, "error": None,
        "incomplete_details": {"reason": "max_output_tokens"} if status == "incomplete" else None,
        "output": [{"id": "msg_offline_test", "type": "message", "role": "assistant",
                    "status": "completed", "content": [
                        {"type": "output_text", "text": content, "annotations": []},
                    ]}],
        "parallel_tool_calls": False, "tools": [], "tool_choice": "none",
        "usage": {"input_tokens": 100, "output_tokens": 50, "total_tokens": 150,
                  "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                  "output_tokens_details": {"reasoning_tokens": 20}} if usage else None,
    }
    data.update(updates)
    return Response.model_validate(data)


class FakeClient:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.options = []
        self.requests = []
        self.responses = self

    def with_options(self, **options):
        self.options.append(options)
        return self

    def create(self, **params):
        self.requests.append(deepcopy(params))
        result = self.outcomes.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class OpenAIProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ledger = SpendingLedger(Path(self.temp.name) / "spending.sqlite3")
        self.workflow_id = uuid4()
        self.request = GenerationRequest(
            task="offline-adapter-test", system_instructions="Trusted instructions.",
            user_prompt="Untrusted task data.", output_schema=Output.model_json_schema(),
            max_output_tokens=128,
        )
        self.addCleanup(patch.stopall)
        patch("socket.create_connection", side_effect=AssertionError("Network prohibited")).start()
        patch("socket.getaddrinfo", side_effect=AssertionError("DNS prohibited")).start()

    def provider(self, *outcomes, **kwargs):
        # Enable execution only against this in-memory fake, never the network.
        kwargs.setdefault("allow_live", True)
        client = FakeClient(*(outcomes or (api_response(),)))
        provider = OpenAIProvider(ledger=self.ledger, budget_workflow_id=self.workflow_id,
                                  client=client, **kwargs)
        return provider, client

    def test_request_mapping_and_safe_capabilities(self):
        provider, client = self.provider()
        provider.generate(self.request)
        params = client.requests[0]
        self.assertEqual(params["model"], "gpt-6.1-terra")
        self.assertEqual(params["instructions"], self.request.system_instructions)
        self.assertEqual(params["input"], [{"role": "user", "content": self.request.user_prompt}])
        self.assertEqual(params["max_output_tokens"], 128)
        self.assertEqual(params["tools"], [])
        self.assertEqual(params["tool_choice"], "none")
        self.assertEqual(params["service_tier"], "default")
        self.assertEqual(params["prompt_cache_options"], {"mode": "explicit"})
        for field in ("store", "background", "stream"):
            self.assertIs(params[field], False)
        self.assertEqual(params["truncation"], "disabled")
        self.assertNotIn("temperature", params)
        self.assertEqual(params["reasoning"], {"effort": "none"})
        self.assertEqual(client.options, [{"max_retries": 0, "timeout": 60}])

    def test_response_metadata_and_reasoning_not_double_counted(self):
        response = api_response(model="gpt-6.1-terra-2026-12-01")
        response._request_id = "req_offline_test"
        provider, _ = self.provider(response)
        result = provider.generate(self.request)
        self.assertEqual(result.provider, "openai")
        self.assertEqual(result.model, "gpt-6.1-terra-2026-12-01")
        self.assertEqual(result.request_id, "req_offline_test")
        self.assertEqual(result.usage.input_tokens, 100)
        self.assertEqual(result.usage.output_tokens, 50)
        self.assertEqual(result.usage.total_tokens, 150)
        self.assertFalse(result.is_simulated)
        self.assertFalse(result.usage.is_simulated)
        self.assertEqual(parse_structured_response(result, Output).message, "OK")
        self.assertEqual(self.ledger.records()[0].usage_cost_usd, Decimal("0.00035"))

    def test_response_id_fallback(self):
        provider, _ = self.provider()
        self.assertEqual(provider.generate(self.request).request_id, "resp_offline_test")

    def test_missing_usage_keeps_reservation(self):
        provider, _ = self.provider(api_response(usage=False))
        response = provider.generate(self.request)
        self.assertIsNone(response.usage)
        row = self.ledger.records()[0]
        self.assertFalse(row.usage_known)
        self.assertIsNone(row.usage_cost_usd)
        self.assertEqual(row.accounted_usd, row.estimated_usd)

    def test_partial_usage_is_preserved_without_invented_total(self):
        response = api_response()
        response.usage = SimpleNamespace(input_tokens=100, output_tokens=None)
        provider, _ = self.provider(response)
        result = provider.generate(self.request)
        self.assertEqual(result.usage.input_tokens, 100)
        self.assertIsNone(result.usage.output_tokens)
        self.assertIsNone(result.usage.total_tokens)
        self.assertFalse(self.ledger.records()[0].usage_known)

    def test_invalid_reported_usage_remains_unknown(self):
        response = api_response()
        response.usage = SimpleNamespace(input_tokens=-1, output_tokens=50)
        provider, _ = self.provider(response)
        self.assertIsNone(provider.generate(self.request).usage)
        self.assertFalse(self.ledger.records()[0].usage_known)

    def test_incomplete_output_and_token_limit(self):
        provider, _ = self.provider(api_response(status="incomplete"))
        result = provider.generate(self.request)
        self.assertEqual(result.status, "length_limited")
        self.assertEqual(result.usage.output_tokens, 50)
        with self.assertRaises(InvalidResponseError):
            parse_structured_response(result, Output)
        self.assertTrue(self.ledger.records()[0].usage_known)

    def test_refusal_without_exposing_refusal_text(self):
        response = api_response()
        response.output[0].content = [SimpleNamespace(type="refusal", refusal=PRIVATE)]
        provider, _ = self.provider(response)
        result = provider.generate(self.request)
        self.assertEqual(result.status, "refused")
        self.assertEqual(result.content, "")
        with self.assertRaises(InvalidResponseError):
            parse_structured_response(result, Output)

    def test_malformed_json_and_schema_invalid_keep_usage(self):
        for content in (PRIVATE, '{"message":12}', '{"extra":"' + PRIVATE + '"}'):
            with self.subTest(content=content):
                provider, _ = self.provider(api_response(content))
                response = provider.generate(self.request)
                with self.assertRaises(InvalidResponseError) as caught:
                    parse_structured_response(response, Output)
                self.assertIsNone(caught.exception.__context__)
                self.assertNotIn(PRIVATE, str(caught.exception))
                self.assertEqual(response.usage.total_tokens, 150)
                self.assertTrue(self.ledger.records()[-1].usage_known)

    def test_malformed_envelope_fails_safely_with_usage_accounted(self):
        response = api_response(status="failed")
        provider, _ = self.provider(response)
        with self.assertRaises(InvalidResponseError) as caught:
            provider.generate(self.request)
        self.assertIsNone(caught.exception.__context__)
        self.assertTrue(self.ledger.records()[0].usage_known)

    def test_default_bounded_output_when_agent_omits_limit(self):
        provider, client = self.provider()
        provider.generate(self.request.model_copy(update={"max_output_tokens": None}))
        self.assertEqual(client.requests[0]["max_output_tokens"], 4096)

    def test_unsupported_request_parameters_do_not_call_or_reserve(self):
        provider, client = self.provider()
        for updates in ({"model": "unpriced-model"}, {"max_output_tokens": 4097},
                        {"temperature": 2.1}, {"temperature": -1},
                        {"user_prompt": " "}):
            with self.subTest(updates=updates), self.assertRaises(ProviderConfigurationError):
                provider.generate(self.request.model_copy(update=updates))
        self.assertFalse(client.requests)
        self.assertFalse(self.ledger.records())

    def test_temperature_restriction_for_reasoning_models(self):
        provider, client = self.provider(settings=OpenAISettings(reasoning_effort="low"))
        with self.assertRaises(ProviderConfigurationError):
            provider.generate(self.request.model_copy(update={"temperature": 0.5}))
        self.assertFalse(client.requests)
        provider, client = self.provider()
        provider.generate(self.request.model_copy(update={"temperature": 0.5}))
        self.assertEqual(client.requests[0]["temperature"], 0.5)

    def test_unknown_model_pricing_and_policy_rejected(self):
        for kwargs in (
            {"settings": OpenAISettings(model="unknown")},
            {"settings": OpenAISettings(reasoning_effort="unsupported")},
            {"pricing": TERRA_PRICING.model_copy(update={"model": "different"})},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ProviderConfigurationError):
                self.provider(**kwargs)

    def test_custom_default_needs_matching_explicit_pricing_and_policy(self):
        # Configuration example only: this does not assert any real model exists.
        provider, client = self.provider(
            api_response(model="fictional-test-model"),
            settings=OpenAISettings(model="fictional-test-model"),
            pricing=TERRA_PRICING.model_copy(update={"model": "fictional-test-model"}),
            policy=OpenAIModelPolicy(model="fictional-test-model"),
        )
        provider.generate(self.request)
        self.assertEqual(client.requests[0]["model"], "fictional-test-model")

    def test_unexpected_returned_model_cannot_inherit_configured_pricing(self):
        provider, _ = self.provider(api_response(model="unpriced-returned-model"))
        with self.assertRaises(InvalidResponseError):
            provider.generate(self.request)
        self.assertEqual(self.ledger.records()[0].state, "reserved")

    def test_live_opt_in_requires_a_boolean(self):
        with self.assertRaises(ProviderConfigurationError):
            self.provider(allow_live="false")

    def test_estimate_counts_schema_instructions_unicode_and_overhead(self):
        provider, _ = self.provider()
        original = provider.estimate(self.request)
        expanded = provider.estimate(self.request.model_copy(update={
            "system_instructions": self.request.system_instructions + "\N{ROBOT FACE}" * 50,
        }))
        no_schema = provider.estimate(self.request.model_copy(update={"output_schema": None}))
        self.assertEqual(expanded.input_tokens - original.input_tokens, 200)
        self.assertGreater(original.input_tokens, no_schema.input_tokens)
        self.assertGreater(original.input_tokens, 1024)
        self.assertEqual(original.estimated_usd,
                         TERRA_PRICING.cost(original.input_tokens, 128))
        self.assertFalse(self.ledger.records())

    def test_large_input_rejected_before_call(self):
        provider, client = self.provider()
        with self.assertRaises(ProviderConfigurationError):
            provider.generate(self.request.model_copy(update={"user_prompt": "a" * 64000}))
        self.assertFalse(client.requests)

    def test_schema_projection_for_all_worker_contracts(self):
        for model in (ResearchBrief, VideoScript, ScriptFactCheckReport):
            original = model.model_json_schema()
            before = deepcopy(original)
            result = structured_output_schema(original)
            self.assertEqual(original, before)

            def inspect(node):
                self.assertNotIn("default", node)
                self.assertNotIn("const", node)
                self.assertNotEqual(node.get("format"), "uri")
                if node.get("type") == "object":
                    self.assertIs(node["additionalProperties"], False)
                    self.assertEqual(node["required"], list(node.get("properties", {})))
                for key in ("$defs", "properties"):
                    for child in node.get(key, {}).values():
                        inspect(child)
                for child in node.get("anyOf", []):
                    inspect(child)
                if "items" in node:
                    inspect(node["items"])
            inspect(result)
        source = structured_output_schema(ResearchBrief.model_json_schema())["$defs"]["Source"]
        self.assertIn("publication_date", source["required"])
        self.assertIn({"type": "null"}, source["properties"]["publication_date"]["anyOf"])
        self.assertEqual(source["properties"]["id"]["format"], "uuid")

    def test_schema_output_configuration(self):
        provider, client = self.provider()
        provider.generate(self.request)
        config = client.requests[0]["text"]["format"]
        self.assertEqual(config["type"], "json_schema")
        self.assertIs(config["strict"], True)
        self.assertEqual(config["schema"]["required"], ["message"])

    def test_unsupported_schema_constructs_fail_before_call(self):
        provider, client = self.provider()
        for schema in (
            {"anyOf": [{"type": "object"}]},
            {"type": "object", "additionalProperties": {"type": "string"}},
            {"type": "object", "allOf": []},
            {"type": "object", "properties": {"x": {"$ref": "https://invalid.example"}}},
            {"type": "object", "properties": {"x": {"type": "string", "format": "unknown"}}},
        ):
            with self.subTest(schema=schema), self.assertRaises(ProviderConfigurationError):
                provider.generate(self.request.model_copy(update={"output_schema": schema}))
        self.assertFalse(client.requests)

    def test_sdk_error_mapping_and_secret_protection(self):
        request = httpx.Request("POST", "https://api.openai.com/v1/responses")
        cases = [
            (sdk.AuthenticationError(PRIVATE, response=httpx.Response(401, request=request), body=None), AuthenticationError),
            (sdk.RateLimitError(PRIVATE, response=httpx.Response(429, request=request), body=None), RateLimitError),
            (sdk.RateLimitError(PRIVATE, response=httpx.Response(429, request=request),
                                body={"code": "insufficient_quota"}), InsufficientQuotaError),
            (sdk.APITimeoutError(request=request), ProviderTimeoutError),
            (sdk.APIConnectionError(message=PRIVATE, request=request), ProviderConnectionError),
            (sdk.BadRequestError(PRIVATE, response=httpx.Response(400, request=request), body=None), RequestRejectedError),
            (sdk.PermissionDeniedError(PRIVATE, response=httpx.Response(403, request=request), body=None), RequestRejectedError),
            (sdk.InternalServerError(PRIVATE, response=httpx.Response(500, request=request), body=None), ProviderServiceError),
            (sdk.APIResponseValidationError(response=httpx.Response(200, request=request), body=PRIVATE), InvalidResponseError),
        ]
        for original, expected in cases:
            with self.subTest(expected=expected):
                provider, client = self.provider(original)
                # A distinct budget scope for each error; shared month still applies.
                provider.budget_workflow_id = uuid4()
                with self.assertRaises(expected) as caught:
                    provider.generate(self.request)
                self.assertIsNone(caught.exception.__context__)
                self.assertIsNone(caught.exception.__cause__)
                self.assertNotIn(PRIVATE, "".join(traceback.format_exception(caught.exception)))
                self.assertEqual(len(client.requests), 1)
                self.assertEqual(self.ledger.records()[-1].state, "reserved")
        self.assertTrue(ProviderConnectionError.retryable)
        self.assertFalse(InsufficientQuotaError.retryable)

    def test_no_live_opt_in_never_reads_credentials_or_reserves(self):
        provider = OpenAIProvider(ledger=self.ledger, budget_workflow_id=self.workflow_id)
        with patch("studioflow_ai.providers.openai.os.environ.get", side_effect=AssertionError("No key reads")):
            with self.assertRaises(ProviderConfigurationError):
                provider.generate(self.request)
        self.assertFalse(self.ledger.records())

    def test_missing_key_is_safe_before_reservation(self):
        provider = OpenAIProvider(ledger=self.ledger, budget_workflow_id=self.workflow_id, allow_live=True)
        with patch("studioflow_ai.providers.openai.os.environ.get", return_value=None):
            with self.assertRaises(AuthenticationError):
                provider.generate(self.request)
        self.assertFalse(self.ledger.records())

    def test_injected_client_cannot_bypass_disabled_execution(self):
        provider, client = self.provider(allow_live=False)
        with self.assertRaises(ProviderConfigurationError):
            provider.generate(self.request)
        self.assertFalse(client.requests)
        self.assertFalse(self.ledger.records())

    def test_sdk_constructor_retries_timeout_and_explicit_endpoint(self):
        fake = FakeClient(api_response())
        provider = OpenAIProvider(ledger=self.ledger, budget_workflow_id=self.workflow_id, allow_live=True)
        with patch("studioflow_ai.providers.openai.os.environ.get", return_value="fictional-unit-test-key"), \
                patch("studioflow_ai.providers.openai.sdk.OpenAI", return_value=fake) as constructor:
            provider.generate(self.request)
        self.assertEqual(constructor.call_args.kwargs["max_retries"], 0)
        self.assertEqual(constructor.call_args.kwargs["timeout"], 60)
        self.assertEqual(constructor.call_args.kwargs["base_url"], "https://api.openai.com/v1")

    def test_actual_installed_sdk_serializes_request_with_offline_http_transport(self):
        calls = []
        def respond(request):
            calls.append(json.loads(request.content))
            return httpx.Response(200, json=api_response().model_dump(mode="json"),
                                  headers={"x-request-id": "req_sdk_fake"})
        with httpx.Client(transport=httpx.MockTransport(respond), trust_env=False) as http:
            with sdk.OpenAI(api_key="fictional-unit-test-key", http_client=http,
                            base_url="https://api.openai.com/v1") as client:
                provider = OpenAIProvider(ledger=self.ledger, budget_workflow_id=self.workflow_id,
                                          client=client, allow_live=True)
                result = provider.generate(self.request)
        self.assertEqual(len(calls), 1)
        self.assertEqual(result.request_id, "req_sdk_fake")
        self.assertEqual(calls[0]["prompt_cache_options"], {"mode": "explicit"})

    def test_actual_sdk_does_not_retry_server_errors(self):
        calls = []
        def fail(request):
            calls.append(request)
            return httpx.Response(500, json={"error": {"message": PRIVATE, "type": "server_error"}})
        with httpx.Client(transport=httpx.MockTransport(fail), trust_env=False) as http:
            with sdk.OpenAI(api_key="fictional-unit-test-key", http_client=http,
                            base_url="https://api.openai.com/v1", max_retries=2) as client:
                provider = OpenAIProvider(ledger=self.ledger, budget_workflow_id=self.workflow_id,
                                          client=client, allow_live=True)
                with self.assertRaises(ProviderServiceError):
                    provider.generate(self.request)
        self.assertEqual(len(calls), 1)

    def test_budget_denial_makes_no_api_call(self):
        from studioflow_ai.providers import BudgetLimits
        self.ledger = SpendingLedger(Path(self.temp.name) / "tiny.sqlite3",
                                     limits=BudgetLimits(workflow_usd=Decimal("0.000001")))
        provider, client = self.provider()
        with self.assertRaises(BudgetExceededError):
            provider.generate(self.request)
        self.assertFalse(client.requests)

    def test_existing_workflow_accepts_three_separate_openai_adapters_offline(self):
        original, request = make_demo_workflow("awaiting_human_review")
        # The established offline workflow supplies deterministic fake API content.
        synthetic = original.run(request)
        contents = [synthetic.research.brief.model_dump_json(),
                    synthetic.scriptwriting.script.model_dump_json(),
                    synthetic.factchecking.report.model_dump_json()]
        providers, clients = zip(*(self.provider(api_response(content)) for content in contents))
        result = ContentWorkflow(*providers).run(request)
        self.assertEqual(result.status, "awaiting_human_review")
        self.assertTrue(result.input_is_synthetic)
        self.assertFalse(result.is_simulated)
        self.assertEqual(len(self.ledger.records()), 3)
        self.assertTrue(all(len(client.requests) == 1 for client in clients))
        self.assertEqual(result.usage.actual_known_output_tokens, 150)
        self.assertEqual(result.human_approval, "not_approved")

    def test_workflow_keeps_usage_after_local_validation_failure(self):
        original, request = make_demo_workflow("awaiting_human_review")
        provider, _ = self.provider(api_response(PRIVATE))
        result = ContentWorkflow(provider, MockAIProvider([]), MockAIProvider([])).run(request)
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.stages[0].usage.output_tokens, 50)
        self.assertEqual(result.usage.actual_known_input_tokens, 100)
        self.assertNotIn(PRIVATE, result.model_dump_json())

    def test_real_downstream_adapter_preserves_mock_and_synthetic_origins(self):
        original, request = make_demo_workflow("awaiting_human_review")
        upstream = original.run(request)
        script, _ = self.provider(api_response(upstream.scriptwriting.script.model_dump_json()))
        review, _ = self.provider(api_response(upstream.factchecking.report.model_dump_json()))
        result = ContentWorkflow(
            MockAIProvider([upstream.research.brief.model_dump_json()]), script, review,
        ).run(request)
        self.assertEqual(result.status, "awaiting_human_review")
        self.assertTrue(result.is_simulated)
        self.assertTrue(result.input_is_synthetic)
        self.assertTrue(result.scriptwriting.is_simulated)
        self.assertFalse(result.scriptwriting.provider_is_simulated)
        self.assertFalse(result.factchecking.provider_is_simulated)
        self.assertEqual(result.publication_status, "not_authorized")

    def test_dry_run_default_and_provider_selection_do_not_read_key(self):
        def no_key_reads(name, default=None):
            if name == "OPENAI_API_KEY":
                raise AssertionError("No key reads")
            return default
        for args in ([], ["--provider", "openai"]):
            stream = StringIO()
            with patch("studioflow_ai.providers.openai.os.environ.get", side_effect=no_key_reads), \
                    patch("studioflow_ai.providers.openai.sdk.OpenAI", side_effect=AssertionError("No client")), \
                    redirect_stdout(stream):
                self.assertEqual(smoke_main(args), 0)
            data = json.loads(stream.getvalue())
            self.assertEqual(data["mode"], "dry_run")
            self.assertEqual(data["network_requests"], 0)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            smoke_main(["--live"])

    def test_explicit_live_smoke_is_tested_only_with_injected_fake_client(self):
        client = FakeClient(api_response('{"message":"StudioFlow connection OK"}'))
        output = StringIO()
        with redirect_stdout(output):
            status = smoke_main(["--provider", "openai", "--live", "--ledger",
                                 str(Path(self.temp.name) / "smoke.sqlite3")], client=client)
        self.assertEqual(status, 0)
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(json.loads(output.getvalue())["spending"]["usage_cost_usd"], "0.00035")

    def test_smoke_safe_failure_with_fake_client(self):
        failure = sdk.APIConnectionError(message=PRIVATE, request=httpx.Request("POST", "https://invalid.example"))
        output = StringIO()
        with redirect_stdout(output):
            status = smoke_main(["--provider", "openai", "--live", "--ledger",
                                 str(Path(self.temp.name) / "smoke.sqlite3")], client=FakeClient(failure))
        self.assertEqual(status, 1)
        self.assertNotIn(PRIVATE, output.getvalue())

    def test_dry_run_terminal_command_offline(self):
        result = subprocess.run([sys.executable, "-m", "scripts.smoke_openai"], cwd=ROOT,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["network_requests"], 0)


if __name__ == "__main__":
    unittest.main()
