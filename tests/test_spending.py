"""Deterministic Decimal accounting, reservations, and durable budget limits."""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from pydantic import ValidationError

from studioflow_ai.providers import (
    BudgetExceededError, BudgetLimits, ModelPricing, SpendingLedger, SpendingLedgerError,
    TERRA_PRICING, TokenUsage,
)


class SpendingTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "spending.sqlite3"
        self.workflow = uuid4()
        self.instant = datetime(2026, 12, 11, tzinfo=timezone.utc)
        self.ledger = self.new_ledger()

    def new_ledger(self, **kwargs):
        return SpendingLedger(self.path, now=lambda: self.instant, **kwargs)

    def reserve(self, ledger=None, *, workflow=None, input_tokens=1000, output_tokens=1000):
        return (ledger or self.ledger).reserve(workflow or self.workflow, TERRA_PRICING,
                                             input_tokens=input_tokens, max_output_tokens=output_tokens)

    def test_verified_pricing_decimal_arithmetic(self):
        self.assertEqual(TERRA_PRICING.cost(1_000_000, 1_000_000), Decimal("6"))
        self.assertEqual(TERRA_PRICING.cost(3, 7), Decimal("0.000038"))
        self.assertEqual(TERRA_PRICING.verified_on.isoformat(), "2026-12-11")
        self.assertEqual(TERRA_PRICING.source, "https://developers.openai.com/api/docs/pricing")
        self.assertEqual(ModelPricing.model_validate_json(TERRA_PRICING.model_dump_json()), TERRA_PRICING)

    def test_limits_and_rates_validation(self):
        for value in ("0", "-1", "NaN", "Infinity"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                BudgetLimits(monthly_usd=value)
            with self.subTest(rate=value), self.assertRaises(ValidationError):
                ModelPricing.model_validate({**TERRA_PRICING.model_dump(), "input_usd_per_million": value})
        for value in (0, -1, True, "3"):
            with self.subTest(calls=value), self.assertRaises(ValidationError):
                BudgetLimits(max_calls_per_workflow=value)
        for counts in ((-1, 1), (True, 1), (1.1, 1), (1, -1)):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                TERRA_PRICING.cost(*counts)

    def test_reservation_precedes_usage(self):
        reservation = self.reserve()
        record = self.ledger.records()[0]
        self.assertEqual(record.reservation_id, reservation)
        self.assertEqual(record.accounted_usd, Decimal("0.006"))
        self.assertEqual(record.estimated_usd, record.accounted_usd)
        self.assertEqual(record.state, "reserved")
        self.assertIsNone(record.usage_cost_usd)
        self.assertFalse(record.usage_known)

    def test_actual_usage_releases_unused_reservation(self):
        reservation = self.reserve()
        self.ledger.settle(reservation, TokenUsage(input_tokens=100, output_tokens=50))
        record = self.ledger.records()[0]
        self.assertEqual(record.accounted_usd, Decimal("0.00035"))
        self.assertEqual(record.usage_cost_usd, record.accounted_usd)
        self.assertEqual(record.state, "settled")
        self.assertTrue(record.usage_known)

    def test_unknown_usage_keeps_estimate(self):
        for usage in (None, TokenUsage(input_tokens=100), TokenUsage(output_tokens=50), TokenUsage()):
            with self.subTest(usage=usage):
                reservation = self.reserve(workflow=uuid4())
                self.ledger.settle(reservation, usage)
                record = self.ledger.records()[-1]
                self.assertEqual(record.accounted_usd, Decimal("0.006"))
                self.assertFalse(record.usage_known)
                self.assertIsNone(record.usage_cost_usd)

    def test_partial_usage_exceeding_estimate_is_a_lower_bound(self):
        reservation = self.reserve()
        self.ledger.settle(reservation, TokenUsage(output_tokens=100_000))
        record = self.ledger.records()[0]
        self.assertEqual(record.accounted_usd, Decimal("0.5"))
        self.assertFalse(record.usage_known)
        with self.assertRaises(BudgetExceededError):
            self.reserve()

    def test_simulated_usage_cannot_settle_live_spending(self):
        reservation = self.reserve()
        self.ledger.settle(reservation, TokenUsage(input_tokens=0, output_tokens=0, is_simulated=True))
        record = self.ledger.records()[0]
        self.assertFalse(record.usage_known)
        self.assertEqual(record.accounted_usd, Decimal("0.006"))

    def test_genuine_zero_usage_is_distinct_from_unknown(self):
        reservation = self.reserve()
        self.ledger.settle(reservation, TokenUsage(input_tokens=0, output_tokens=0))
        self.assertTrue(self.ledger.records()[0].usage_known)
        self.assertEqual(self.ledger.records()[0].accounted_usd, 0)

    def test_workflow_allowance_blocks_before_recording_attempt(self):
        ledger = self.new_ledger(limits=BudgetLimits(workflow_usd=Decimal("0.01")))
        self.reserve(ledger)
        with self.assertRaises(BudgetExceededError):
            self.reserve(ledger)
        self.assertEqual(len(ledger.records()), 1)

    def test_monthly_budget_shared_across_workflows(self):
        ledger = self.new_ledger(limits=BudgetLimits(monthly_usd=Decimal("0.01")))
        self.reserve(ledger, workflow=uuid4())
        with self.assertRaises(BudgetExceededError):
            self.reserve(ledger, workflow=uuid4())

    def test_maximum_calls_across_instances_and_restarts(self):
        for _ in range(3):
            reservation = self.reserve(self.new_ledger())
            self.new_ledger().settle(reservation, TokenUsage(input_tokens=1, output_tokens=1))
        with self.assertRaises(BudgetExceededError):
            self.reserve(self.new_ledger())
        self.assertEqual(len(self.new_ledger().records()), 3)

    def test_actual_separate_process_sees_existing_reservations(self):
        self.reserve()
        code = """from pathlib import Path
import sys
from uuid import UUID
from studioflow_ai.providers import SpendingLedger, TERRA_PRICING
ledger = SpendingLedger(Path(sys.argv[1]))
ledger.reserve(UUID(sys.argv[2]), TERRA_PRICING, input_tokens=1000, max_output_tokens=1000)
print(len(ledger.records()))
"""
        result = subprocess.run([sys.executable, "-c", code, str(self.path), str(self.workflow)],
                                cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "2")
        self.assertEqual(len(self.new_ledger().records()), 2)

    def test_crash_pending_reservation_never_auto_refunded(self):
        self.reserve()
        restarted = self.new_ledger(limits=BudgetLimits(workflow_usd=Decimal("0.01")))
        with self.assertRaises(BudgetExceededError):
            self.reserve(restarted)
        self.assertEqual(restarted.records()[0].state, "reserved")

    def test_known_monthly_usage_rolls_over_but_workflow_call_count_does_not(self):
        ledger = self.new_ledger(limits=BudgetLimits(monthly_usd=Decimal("0.01")))
        reservation = self.reserve(ledger)
        ledger.settle(reservation, TokenUsage(input_tokens=1000, output_tokens=1000))
        self.instant = datetime(2027, 1, 1, tzinfo=timezone.utc)
        self.reserve(ledger, workflow=uuid4())
        self.assertEqual(ledger.records()[-1].month, "2027-01")

    def test_unresolved_old_month_remains_encumbered(self):
        ledger = self.new_ledger(limits=BudgetLimits(monthly_usd=Decimal("0.01")))
        self.reserve(ledger)
        self.instant = datetime(2027, 1, 1, tzinfo=timezone.utc)
        with self.assertRaises(BudgetExceededError):
            self.reserve(ledger, workflow=uuid4())

    def test_overestimate_cannot_hide_reported_spending_overrun(self):
        reservation = self.reserve()
        self.ledger.settle(reservation, TokenUsage(input_tokens=1_000_000, output_tokens=1_000_000))
        self.assertEqual(self.ledger.records()[0].accounted_usd, Decimal("6"))
        with self.assertRaises(BudgetExceededError):
            self.reserve(workflow=uuid4())

    def test_settlement_uses_reserved_price_snapshot(self):
        reservation = self.reserve()
        self.ledger.settle(reservation, TokenUsage(input_tokens=1000, output_tokens=1000))
        with sqlite3.connect(self.path) as db:
            pricing = db.execute("SELECT pricing_json FROM spending").fetchone()[0]
        self.assertEqual(ModelPricing.model_validate_json(pricing), TERRA_PRICING)

    def test_duplicate_or_unknown_settlement_fails_closed(self):
        reservation = self.reserve()
        self.ledger.settle(reservation, None)
        for bad_id in (reservation, uuid4()):
            with self.subTest(id=bad_id), self.assertRaises(SpendingLedgerError) as caught:
                self.ledger.settle(bad_id, TokenUsage(input_tokens=0, output_tokens=0))
            self.assertIsNone(caught.exception.__context__)

    def test_corrupt_ledger_fails_closed_without_raw_errors(self):
        bad_path = Path(self.temp.name) / "corrupt.sqlite3"
        bad_path.write_text("PRIVATE-DATA-NOT-A-DATABASE")
        with self.assertRaises(SpendingLedgerError) as caught:
            SpendingLedger(bad_path)
        self.assertNotIn("PRIVATE", str(caught.exception))
        self.assertIsNone(caught.exception.__context__)

    def test_negative_ledger_amount_cannot_create_budget_headroom(self):
        self.reserve()
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE spending SET accounted='-100'")
        with self.assertRaises(SpendingLedgerError):
            self.reserve()

    def test_ledger_contains_no_prompts_or_credentials(self):
        self.reserve()
        with sqlite3.connect(self.path) as db:
            columns = {row[1] for row in db.execute("PRAGMA table_info(spending)")}
        self.assertFalse(columns.intersection({"prompt", "response", "api_key", "sources", "content"}))


if __name__ == "__main__":
    unittest.main()
