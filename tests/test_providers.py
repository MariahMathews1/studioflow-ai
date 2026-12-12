"""Offline provider behavior and untrusted structured handoff validation."""

from copy import deepcopy
import json
from pathlib import Path
import traceback
import unittest
from unittest.mock import patch

from pydantic import BaseModel, ValidationError, model_validator

from studioflow_ai.models import ResearchBrief, VideoProject, VideoScript
from studioflow_ai.providers import (
    AIProvider,
    AuthenticationError,
    GenerationRequest,
    GenerationResponse,
    InvalidResponseError,
    MockAIProvider,
    MockResponsesExhaustedError,
    ProviderError,
    ProviderTimeoutError,
    RateLimitError,
    TokenUsage,
    parse_structured_response,
)


FIXTURE = Path(__file__).parent / "fixtures" / "synthetic_pilot.json"
UNKNOWN_ID = "ffffffff-ffff-4fff-8fff-ffffffffffff"


def request(**changes) -> GenerationRequest:
    return GenerationRequest.model_validate({
        "task": "synthetic-research",
        "system_instructions": "Return synthetic test data only.",
        "user_prompt": "Return the fictional printer brief.",
        **changes,
    })


def response(content: str = "SYNTHETIC response", **changes) -> GenerationResponse:
    return GenerationResponse.model_validate({
        "content": content,
        "provider": "mock",
        "model": "mock-v1",
        "status": "completed",
        **changes,
    })


class ProviderContractTests(unittest.TestCase):
    def test_valid_request_with_pydantic_json_schema(self) -> None:
        schema = ResearchBrief.model_json_schema()
        sample = request(
            model="test-model", temperature=0, max_output_tokens=2000,
            output_schema=schema,
        )
        self.assertEqual(sample.output_schema, schema)
        self.assertEqual(sample.max_output_tokens, 2000)
        self.assertEqual(
            GenerationRequest.model_validate_json(sample.model_dump_json()), sample
        )

    def test_optional_request_settings_default_to_none(self) -> None:
        sample = request()
        for field in ("model", "temperature", "max_output_tokens", "output_schema"):
            self.assertIsNone(getattr(sample, field))

    def test_invalid_request_fields(self) -> None:
        for field, values in {
            "task": ["", " "],
            "system_instructions": ["", "\n"],
            "user_prompt": ["", " "],
            "model": [" "],
            "temperature": [-1, True, "0.5", float("nan"), float("inf")],
            "max_output_tokens": [0, -1, True, "20", 1.5],
            "output_schema": [[], "not a schema", {"bad": object()}],
        }.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValidationError):
                        request(**{field: value})

    def test_missing_and_extra_envelope_fields(self) -> None:
        for sample in (request(), response()):
            model = type(sample)
            data = sample.model_dump()
            with self.assertRaises(ValidationError):
                model.model_validate({**data, "unexpected": "value"})
            required = (
                ("task", "system_instructions", "user_prompt")
                if model is GenerationRequest
                else ("content", "provider", "model", "status")
            )
            for field in required:
                with self.subTest(model=model.__name__, field=field):
                    without_field = {key: value for key, value in data.items() if key != field}
                    with self.assertRaises(ValidationError):
                        model.model_validate(without_field)

    def test_valid_response_round_trip_and_usage_total(self) -> None:
        usage = TokenUsage(input_tokens=12, output_tokens=8)
        sample = response(usage=usage, request_id="request-1")
        self.assertEqual(sample.usage.total_tokens, 20)
        self.assertFalse(sample.is_simulated)
        self.assertEqual(
            GenerationResponse.model_validate_json(sample.model_dump_json()), sample
        )
        # The total is derived, never a second independently editable count.
        self.assertNotIn("total_tokens", usage.model_dump())
        with self.assertRaises(ValidationError):
            TokenUsage(input_tokens=12, output_tokens=8, total_tokens=99)

    def test_invalid_token_counts(self) -> None:
        for field in ("input_tokens", "output_tokens"):
            for value in (-1, True, 1.5, "12", float("inf"), float("nan")):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValidationError):
                        TokenUsage(**{field: value})
        self.assertEqual(TokenUsage(input_tokens=0, output_tokens=0).total_tokens, 0)

    def test_unavailable_and_partial_usage_is_not_zero(self) -> None:
        self.assertIsNone(response().usage)
        for usage in (
            TokenUsage(), TokenUsage(input_tokens=0), TokenUsage(output_tokens=4)
        ):
            self.assertIsNone(usage.total_tokens)
            self.assertIsNone(response(usage=usage).usage.total_tokens)

    def test_response_status_and_metadata_validation(self) -> None:
        for status in ("completed", "length_limited", "refused"):
            self.assertEqual(response("", status=status).status, status)
        for field, value in (
            ("provider", " "), ("model", ""), ("request_id", ""),
            ("status", "unknown"), ("content", None), ("is_simulated", "true"),
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    response(**{field: value})

    def test_simulation_labels_must_agree(self) -> None:
        for simulated in (False, True):
            usage = TokenUsage(input_tokens=10, is_simulated=simulated)
            self.assertEqual(
                response(usage=usage, is_simulated=simulated).usage, usage
            )
            with self.assertRaises(ValidationError):
                response(usage=usage, is_simulated=not simulated)

    def test_prompts_and_raw_content_preserve_whitespace(self) -> None:
        text = "\n  preserve this whitespace  \n"
        self.assertEqual(request(user_prompt=text).user_prompt, text)
        self.assertEqual(request(system_instructions=text).system_instructions, text)
        self.assertEqual(response(text).content, text)

    def test_envelope_fields_are_frozen(self) -> None:
        with self.assertRaises(ValidationError):
            request().task = "other"
        with self.assertRaises(ValidationError):
            response().content = "other"


class MockProviderTests(unittest.TestCase):
    def test_configurable_deterministic_response_sequence(self) -> None:
        configured = ["SYNTHETIC first", "SYNTHETIC second"]
        first = MockAIProvider(configured)
        second = MockAIProvider(configured)
        results = [first.generate(request()), first.generate(request())]
        self.assertEqual(results, [second.generate(request()), second.generate(request())])
        self.assertEqual([item.content for item in results], configured)
        self.assertEqual([item.request_id for item in results], ["mock-1", "mock-2"])
        self.assertTrue(all(item.is_simulated for item in results))

    def test_full_response_configuration_and_simulated_usage(self) -> None:
        configured = response(
            "SYNTHETIC partial", provider="configured-provider", model="test-model",
            usage=TokenUsage(input_tokens=20, output_tokens=5),
            request_id="test-123", status="length_limited",
        )
        result = MockAIProvider([configured]).generate(request(model="ignored-model"))
        self.assertEqual(result.provider, "mock")
        self.assertEqual(result.model, "test-model")
        self.assertEqual(result.status, "length_limited")
        self.assertEqual(result.request_id, "test-123")
        self.assertEqual(result.usage.total_tokens, 25)
        self.assertTrue(result.is_simulated)
        self.assertTrue(result.usage.is_simulated)
        self.assertFalse(configured.is_simulated)

    def test_mock_does_not_invent_usage(self) -> None:
        result = MockAIProvider(["SYNTHETIC no usage"]).generate(request())
        self.assertIsNone(result.usage)

    def test_partial_mock_usage_remains_unknown(self) -> None:
        result = MockAIProvider([
            response(usage=TokenUsage(input_tokens=2))
        ]).generate(request())
        self.assertTrue(result.usage.is_simulated)
        self.assertIsNone(result.usage.output_tokens)
        self.assertIsNone(result.usage.total_tokens)

    def test_history_records_calls_including_failures_as_isolated_snapshots(self) -> None:
        provider = MockAIProvider(["SYNTHETIC success", ProviderTimeoutError()])
        original = request(output_schema={"type": "object"})
        provider.generate(original)
        original.output_schema["type"] = "string"
        with self.assertRaises(ProviderTimeoutError):
            provider.generate(request(task="failed"))
        with self.assertRaises(MockResponsesExhaustedError):
            provider.generate(request(task="exhausted"))
        self.assertEqual([item.task for item in provider.requests], [
            "synthetic-research", "failed", "exhausted"
        ])
        snapshot = provider.requests
        self.assertEqual(snapshot[0].output_schema["type"], "object")
        snapshot[0].output_schema["type"] = "array"
        self.assertEqual(provider.requests[0].output_schema["type"], "object")

    def test_exhaustion_is_explicit_and_never_repeats_last_response(self) -> None:
        for configured in ([], ["SYNTHETIC once"]):
            provider = MockAIProvider(configured)
            if configured:
                provider.generate(request())
            with self.assertRaises(MockResponsesExhaustedError) as caught:
                provider.generate(request())
            self.assertFalse(caught.exception.retryable)

    def test_failures_consume_one_outcome_without_automatic_retry(self) -> None:
        for error_type in (
            ProviderError, AuthenticationError, RateLimitError,
            ProviderTimeoutError, InvalidResponseError,
        ):
            with self.subTest(error=error_type.__name__):
                provider = MockAIProvider([error_type(), "SYNTHETIC recovery"])
                with self.assertRaises(error_type):
                    provider.generate(request())
                self.assertEqual(len(provider.requests), 1)
                self.assertEqual(provider.generate(request()).content, "SYNTHETIC recovery")

    def test_invalid_mock_configuration_is_rejected(self) -> None:
        with self.assertRaises(TypeError):
            MockAIProvider([{"content": "unvalidated envelope"}])

    def test_dependency_injection_uses_structural_protocol(self) -> None:
        def generate_once(provider: AIProvider) -> GenerationResponse:
            return provider.generate(request())

        class AnotherOfflineProvider:
            # No AIProvider inheritance required to satisfy the interface.
            def generate(self, request: GenerationRequest) -> GenerationResponse:
                return response("SYNTHETIC alternate", is_simulated=True)

        self.assertEqual(
            generate_once(MockAIProvider(["SYNTHETIC mock"])).content, "SYNTHETIC mock"
        )
        self.assertEqual(generate_once(AnotherOfflineProvider()).content, "SYNTHETIC alternate")

    def test_generation_and_structured_validation_need_no_network(self) -> None:
        with (
            patch("socket.socket", side_effect=AssertionError("Network forbidden")) as socket,
            patch("socket.create_connection", side_effect=AssertionError("Network forbidden")) as connect,
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS forbidden")) as dns,
        ):
            project = VideoProject.model_validate_json(FIXTURE.read_text())
            provider = MockAIProvider([project.research_briefs[0].model_dump_json()])
            parsed = parse_structured_response(provider.generate(request()), ResearchBrief)
        self.assertEqual(parsed, project.research_briefs[0])
        socket.assert_not_called()
        connect.assert_not_called()
        dns.assert_not_called()


class ProviderErrorTests(unittest.TestCase):
    def test_retryable_classification(self) -> None:
        for error_type, retryable in (
            (ProviderError, False), (AuthenticationError, False),
            (RateLimitError, True), (ProviderTimeoutError, True),
            (InvalidResponseError, False), (MockResponsesExhaustedError, False),
        ):
            with self.subTest(error=error_type.__name__):
                error = error_type()
                self.assertIsInstance(error, ProviderError)
                self.assertEqual(error.retryable, retryable)

    def test_errors_do_not_accept_sensitive_free_text_messages(self) -> None:
        for error_type in (ProviderError, AuthenticationError, RateLimitError, ProviderTimeoutError):
            with self.subTest(error=error_type.__name__):
                with self.assertRaises(TypeError):
                    error_type("secret credential or raw SDK response")


class StructuredResponseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = json.loads(FIXTURE.read_text())
        self.brief = self.data["research_briefs"][0]

    def parse(self, data, expected_model=ResearchBrief):
        result = MockAIProvider([json.dumps(data)]).generate(request())
        return parse_structured_response(result, expected_model)

    def test_research_brief_compatibility_and_aggregate_round_trip(self) -> None:
        parsed = self.parse(self.brief)
        self.assertIn("SYNTHETIC", parsed.summary)
        self.assertEqual(parsed, ResearchBrief.model_validate(self.brief))
        aggregate = {**self.data, "research_briefs": [parsed.model_dump(mode="json")]}
        self.assertEqual(VideoProject.model_validate(aggregate), VideoProject.model_validate(self.data))

    def test_malformed_json_including_empty_content_is_rejected(self) -> None:
        for content in ("", "{broken secret", "```json\n{}\n```", '{} trailing'):
            with self.subTest(content=content):
                with self.assertRaises(InvalidResponseError) as caught:
                    parse_structured_response(response(content), ResearchBrief)
                self.assertEqual(caught.exception.issues[0].error_type, "json_invalid")
                self.assertIsNone(caught.exception.__context__)
                self.assertNotIn("secret", str(caught.exception))

    def test_schema_invalid_json_preserves_safe_diagnostics(self) -> None:
        invalid = {**self.brief, "project_id": "sensitive invalid ID", "summary": " "}
        with self.assertRaises(InvalidResponseError) as caught:
            self.parse(invalid)
        issues = caught.exception.issues
        self.assertIn(("project_id",), [issue.location for issue in issues])
        self.assertIn("uuid_parsing", [issue.error_type for issue in issues])
        self.assertNotIn("sensitive", str(caught.exception))
        self.assertNotIn("sensitive", repr(issues))
        self.assertIsNone(caught.exception.__context__)

    def test_missing_fields_and_wrong_json_shape_are_rejected(self) -> None:
        for data in ({}, [], None, "SYNTHETIC plain JSON string"):
            with self.subTest(data=data):
                with self.assertRaises(InvalidResponseError):
                    self.parse(data)

    def test_contract_local_reference_validators_still_run(self) -> None:
        invalid = deepcopy(self.brief)
        invalid["claims"][0]["source_ids"] = [UNKNOWN_ID]
        with self.assertRaises(InvalidResponseError) as caught:
            self.parse(invalid)
        self.assertIn("value_error", [issue.error_type for issue in caught.exception.issues])
        self.assertNotIn(UNKNOWN_ID, repr(caught.exception.issues))

    def test_project_relationship_validation_is_separate(self) -> None:
        script = deepcopy(self.data["scripts"][0])
        script["research_brief_id"] = UNKNOWN_ID
        parsed = self.parse(script, VideoScript)
        self.assertEqual(str(parsed.research_brief_id), UNKNOWN_ID)
        with self.assertRaisesRegex(ValidationError, "unknown research brief"):
            VideoProject.model_validate({**self.data, "scripts": [parsed.model_dump(mode="json")]})

    def test_incomplete_or_refused_responses_are_not_parsed_as_success(self) -> None:
        for status in ("length_limited", "refused"):
            with self.subTest(status=status):
                with self.assertRaises(InvalidResponseError):
                    parse_structured_response(response(json.dumps(self.brief), status=status), ResearchBrief)

    def test_custom_validator_messages_and_unknown_keys_are_not_exposed(self) -> None:
        class RejectingContract(BaseModel):
            text: str

            @model_validator(mode="after")
            def reject(self):
                raise ValueError(f"Sensitive validator text: {self.text}")

        class MappingContract(BaseModel):
            values: dict[str, int]

        for data, model in (
            ({"text": "secret payload"}, RejectingContract),
            ({**self.brief, "secret extra key": "secret payload"}, ResearchBrief),
            ({"values": {"secret mapping key": "secret invalid integer"}}, MappingContract),
        ):
            with self.subTest(model=model.__name__):
                try:
                    self.parse(data, model)
                except InvalidResponseError as error:
                    self.assertNotIn("secret", "".join(traceback.format_exception(error)))
                    self.assertNotIn("secret", repr(error.issues))
                else:
                    self.fail("Invalid content was accepted")


if __name__ == "__main__":
    unittest.main()
