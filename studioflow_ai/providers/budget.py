"""Small persistent reservation ledger, independent of SDK and editorial state.

Amounts are Decimal USD strings in SQLite, never binary floating point. Uncertain
requests retain their reservation. This is a local guard, not a vendor billing cap.
"""

from collections.abc import Callable
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import Field

from .contracts import ProviderModel, TokenUsage
from .errors import BudgetExceededError, SpendingLedgerError


Money = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
MILLION = Decimal(1_000_000)


class ModelPricing(ProviderModel):
    model: str = Field(min_length=1)
    input_usd_per_million: Money
    output_usd_per_million: Money
    source: str = Field(min_length=1)
    verified_on: date

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        if type(input_tokens) is not int or type(output_tokens) is not int:
            raise ValueError("Token counts must be non-negative integers.")
        if input_tokens < 0 or output_tokens < 0:
            raise ValueError("Token counts must be non-negative integers.")
        return (input_tokens * self.input_usd_per_million
                + output_tokens * self.output_usd_per_million) / MILLION


TERRA_PRICING = ModelPricing(
    model="gpt-6.1-terra", input_usd_per_million=Decimal("1"),
    output_usd_per_million=Decimal("5"),
    source="https://developers.openai.com/api/docs/pricing",
    verified_on=date(2026, 12, 11),
)


class BudgetLimits(ProviderModel):
    monthly_usd: Money = Decimal("5.00")
    workflow_usd: Money = Decimal("0.50")
    max_calls_per_workflow: Annotated[int, Field(gt=0, strict=True)] = 3


class SpendingRecord(ProviderModel):
    reservation_id: UUID
    workflow_id: UUID
    month: str
    model: str
    estimated_usd: Annotated[Decimal, Field(ge=0)]
    accounted_usd: Annotated[Decimal, Field(ge=0)]
    usage_cost_usd: Annotated[Decimal, Field(ge=0)] | None
    usage_known: bool
    state: Literal["reserved", "settled", "usage_unknown"]


class SpendingLedger:
    """Synchronous reservations shared by provider instances using one ledger file.

    BEGIN IMMEDIATE makes the check-and-reserve atomic. No open transaction spans
    a network call. Pending entries survive crashes and are never auto-refunded.
    """

    def __init__(
        self, path: Path, *, limits: BudgetLimits | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.path = Path(path)
        self.limits = BudgetLimits.model_validate((limits or BudgetLimits()).model_dump())
        self._now = now or (lambda: datetime.now(timezone.utc))
        failed = False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self._connect() as db:
                db.execute("""CREATE TABLE IF NOT EXISTS spending (
                    id TEXT PRIMARY KEY, workflow_id TEXT NOT NULL, month TEXT NOT NULL,
                    model TEXT NOT NULL, estimate TEXT NOT NULL, accounted TEXT NOT NULL,
                    usage_cost TEXT, usage_known INTEGER NOT NULL DEFAULT 0,
                    state TEXT NOT NULL, pricing_json TEXT NOT NULL,
                    created_at TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER
                )""")
        except (OSError, sqlite3.Error):
            failed = True
        if failed:
            raise SpendingLedgerError()

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def reserve(
        self, workflow_id: UUID, pricing: ModelPricing, *, input_tokens: int,
        max_output_tokens: int,
    ) -> UUID:
        if not isinstance(workflow_id, UUID):
            raise ValueError("A budget workflow UUID is required.")
        estimate = pricing.cost(input_tokens, max_output_tokens)
        timestamp = self._now()
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("Budget clock must be timezone-aware.")
        timestamp = timestamp.astimezone(timezone.utc)
        month = timestamp.strftime("%Y-%m")
        reservation = uuid4()
        error = None
        try:
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                rows = db.execute("SELECT * FROM spending").fetchall()
                if any(not Decimal(row["accounted"]).is_finite()
                       or Decimal(row["accounted"]) < 0 for row in rows):
                    raise ValueError("Invalid ledger amount.")
                # Unresolved older requests also encumber the current month: a
                # UTC rollover must not erase ambiguous remote billing exposure.
                monthly = sum((Decimal(row["accounted"]) for row in rows
                               if row["month"] == month or not row["usage_known"]), Decimal(0))
                workflow = [row for row in rows if row["workflow_id"] == str(workflow_id)]
                workflow_total = sum((Decimal(row["accounted"]) for row in workflow), Decimal(0))
                if (monthly + estimate > self.limits.monthly_usd
                        or workflow_total + estimate > self.limits.workflow_usd
                        or len(workflow) >= self.limits.max_calls_per_workflow):
                    error = BudgetExceededError()
                else:
                    db.execute("INSERT INTO spending (id,workflow_id,month,model,estimate,"
                               "accounted,state,pricing_json,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                               (str(reservation), str(workflow_id), month, pricing.model,
                                str(estimate), str(estimate), "reserved",
                                pricing.model_dump_json(), timestamp.isoformat()))
        except (sqlite3.Error, OSError, ArithmeticError, ValueError):
            error = SpendingLedgerError()
        if error is not None:
            raise error
        return reservation

    def settle(self, reservation_id: UUID, usage: TokenUsage | None) -> None:
        """Settle complete known usage; hold at least the estimate for unknowns.

        Reported partial usage is a lower bound, never a reason to release funds.
        Pricing is read from the reservation, so changing config cannot reprice
        an already issued request. SDK failures leave the original reserved row.
        """
        error = None
        try:
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("SELECT * FROM spending WHERE id=?", (str(reservation_id),)).fetchone()
                if row is None or row["state"] != "reserved":
                    error = SpendingLedgerError()
                else:
                    pricing = ModelPricing.model_validate_json(row["pricing_json"])
                    known = (usage is not None and not usage.is_simulated
                             and usage.input_tokens is not None and usage.output_tokens is not None)
                    # Simulated usage must never settle a real reservation.
                    actual_usage = usage if usage is not None and not usage.is_simulated else None
                    lower_bound = pricing.cost(
                        actual_usage.input_tokens or 0, actual_usage.output_tokens or 0,
                    ) if actual_usage is not None else Decimal(0)
                    accounted = lower_bound if known else max(Decimal(row["estimate"]), lower_bound)
                    db.execute("UPDATE spending SET accounted=?,usage_cost=?,usage_known=?,state=?,"
                               "input_tokens=?,output_tokens=? WHERE id=?",
                               (str(accounted), str(lower_bound) if known else None, int(known),
                                "settled" if known else "usage_unknown",
                                actual_usage.input_tokens if actual_usage else None,
                                actual_usage.output_tokens if actual_usage else None, str(reservation_id)))
        except (sqlite3.Error, OSError, ArithmeticError, ValueError):
            error = SpendingLedgerError()
        if error is not None:
            raise error

    def records(self) -> tuple[SpendingRecord, ...]:
        records = None
        try:
            with self._connect() as db:
                records = tuple(SpendingRecord(
                    reservation_id=row["id"], workflow_id=row["workflow_id"], month=row["month"],
                    model=row["model"], estimated_usd=row["estimate"], accounted_usd=row["accounted"],
                    usage_cost_usd=row["usage_cost"], usage_known=bool(row["usage_known"]), state=row["state"],
                ) for row in db.execute("SELECT * FROM spending ORDER BY rowid"))
        except (sqlite3.Error, OSError, ArithmeticError, ValueError):
            pass
        if records is None:
            raise SpendingLedgerError()
        return records
