"""The mortgage slice: the loan's terms as effective-dated planning config,
plus everything derivable from them and the balance the ledger already
tracks.

Terms resolve like the rest of the config slice — the latest effective_date
on or before today, ties broken by insertion order — and POST appends a
revision rather than updating, so a refinance and every change to the extra
payment stay queryable. account_id links the liability account instead of
duplicating its balance, which is also why no maturity date is stored: a
date typed by hand goes stale the moment the extra payment changes.

The same terms feed the planners. The forecast and the bridge guardrail
run in today's dollars, and P&I plus extra principal is not in them: it
is fixed in nominal dollars, so its real cost falls every year with
inflation, and it ends at the payoff. mortgage_model resolves that
payment for them, with the one rule both share about which spend levels
contain it. The target, the floor, and a band that starts before the
payoff year were written while the payment was running, so they hold
it; a band that starts in the payoff year or later was written with it
gone, and is charged as entered — taking the payment out of it would
count the payoff twice. Escrow is never part of it. With no terms, no
balance, a payment that never amortizes, or a loan already paid off
there is no model, and every level is read as entered.
"""

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from sereno.api.config import effective_row, get_assumptions
from sereno.api.sourcing import current_age
from sereno.db.connection import get_db
from sereno.engine.mortgage import Amortization, FixedPayment, amortize, split_spend
from sereno.money import to_dollars

router = APIRouter()

Db = Annotated[sqlite3.Connection, Depends(get_db)]

_COLUMNS = "id, effective_date, account_id, annual_rate, monthly_pi, monthly_extra, monthly_escrow"

_LATEST_BALANCE = (
    "SELECT as_of_date, balance_usd FROM balance_entry WHERE account_id = ?"
    " ORDER BY as_of_date DESC, id DESC LIMIT 1"
)


class MortgageDerived(BaseModel):
    """Everything the stored terms and the ledger balance imply. Null as a
    whole when the account has no balance to amortize, or when the payment
    cannot cover one month's interest — there is no payoff to report."""

    balance: float
    balance_as_of: date
    payoff_date: date
    payoff_age: int
    remaining_months: int
    remaining_interest: float
    months_saved: int | None
    interest_saved: float | None
    payment_real_at_payoff: float | None


class Mortgage(BaseModel):
    id: int
    effective_date: date
    account_id: int
    annual_rate: float
    monthly_pi: float
    monthly_extra: float
    monthly_escrow: float
    derived: MortgageDerived | None


class MortgageCreate(BaseModel):
    effective_date: date
    account_id: int
    annual_rate: float = Field(ge=0)
    monthly_pi: float = Field(gt=0)
    monthly_extra: float = Field(default=0, ge=0)
    monthly_escrow: float = Field(default=0, ge=0)


def _month_after(start: date, months: int) -> date:
    """The first of the month ``months`` on from ``start`` — the month the
    last payment lands in, counting from the balance's own month."""
    total = start.year * 12 + start.month - 1 + months
    return date(total // 12, total % 12 + 1, 1)


@dataclass(frozen=True)
class _Schedule:
    """The linked account's newest balance amortized at the full
    payment — P&I plus extra principal."""

    balance: float
    balance_as_of: date
    payment: float
    amortization: Amortization

    @property
    def payoff_date(self) -> date:
        return _month_after(self.balance_as_of, self.amortization.months)


def _schedule(db: sqlite3.Connection, terms: Mortgage) -> _Schedule | None:
    """None when the account has no balance to amortize, or the payment
    cannot cover one month's interest."""
    row = db.execute(_LATEST_BALANCE, (terms.account_id,)).fetchone()
    if row is None:
        return None
    balance = to_dollars(row["balance_usd"])
    payment = terms.monthly_pi + terms.monthly_extra
    amortization = amortize(balance=balance, annual_rate=terms.annual_rate, monthly_payment=payment)
    if amortization is None:
        return None
    return _Schedule(
        balance=balance,
        balance_as_of=date.fromisoformat(row["as_of_date"]),
        payment=payment,
        amortization=amortization,
    )


def _derive(db: sqlite3.Connection, terms: Mortgage) -> MortgageDerived | None:
    resolved = _schedule(db, terms)
    if resolved is None:
        return None
    balance = resolved.balance
    payment = resolved.payment
    schedule = resolved.amortization
    # The P&I-only schedule the extra principal is measured against. None
    # when P&I alone would never amortize: no baseline, so nothing saved.
    baseline = amortize(
        balance=balance, annual_rate=terms.annual_rate, monthly_payment=terms.monthly_pi
    )
    assumption = get_assumptions(db)
    payoff_date = resolved.payoff_date
    return MortgageDerived(
        balance=balance,
        balance_as_of=resolved.balance_as_of,
        payoff_date=payoff_date,
        payoff_age=current_age(payoff_date),
        remaining_months=schedule.months,
        remaining_interest=schedule.total_interest,
        months_saved=None if baseline is None else baseline.months - schedule.months,
        interest_saved=(
            None if baseline is None else baseline.total_interest - schedule.total_interest
        ),
        # Escrow is excluded: it survives payoff, so it is not part of the
        # payment that stops. A fixed nominal payment is worth less every
        # year, and this says how much less by the time it ends.
        payment_real_at_payoff=(
            None
            if assumption is None
            else payment / (1 + assumption.inflation_pct / 100) ** (schedule.months / 12)
        ),
    )


class MortgageAdjustment(BaseModel):
    """Said beside every figure the fixed-payment model touched, so a
    number is never read under the wrong assumption: the payment that
    was split out of the spend levels, the month it ends, and the
    inflation it was deflated by."""

    monthly_payment: float
    payoff_date: date
    inflation_pct: float


@dataclass(frozen=True)
class MortgageModel:
    """The fixed payment as the planners charge it."""

    payment: FixedPayment
    payoff_date: date
    base_year: int
    inflation_pct: float

    def charge(self, year: int, level: float, band_start: int | None = None) -> float:
        """What a spend level costs in a calendar year, in today's
        dollars. band_start is the start year of the band the level
        came from, None for the target or the floor. A band starting in
        the payoff year or later is charged as entered; every other
        level contains the payment, which is swapped for its real cost
        that year."""
        if band_start is not None and band_start >= self.payment.payoff_year:
            return level
        return split_spend(
            level,
            self.payment,
            year=year,
            base_year=self.base_year,
            inflation_pct=self.inflation_pct,
        )

    @property
    def adjustment(self) -> MortgageAdjustment:
        return MortgageAdjustment(
            monthly_payment=self.payment.monthly,
            payoff_date=self.payoff_date,
            inflation_pct=self.inflation_pct,
        )


def mortgage_model(db: sqlite3.Connection, inflation_pct: float | None) -> MortgageModel | None:
    """The effective terms as a fixed payment on the calendar, deflated
    by the caller's inflation figure — the forecast's may be a what-if.
    None without an inflation figure, terms, a schedule, or any payment
    left to make."""
    if inflation_pct is None:
        return None
    row = effective_row(db, "mortgage", _COLUMNS)
    if row is None:
        return None
    resolved = _schedule(db, Mortgage(**dict(row), derived=None))
    if resolved is None or resolved.amortization.months == 0:
        return None
    payoff_date = resolved.payoff_date
    return MortgageModel(
        payment=FixedPayment(
            monthly=resolved.payment,
            final=resolved.amortization.final_payment,
            payoff_year=payoff_date.year,
            payoff_month=payoff_date.month,
        ),
        payoff_date=payoff_date,
        base_year=date.today().year,
        inflation_pct=inflation_pct,
    )


def _mortgage(db: sqlite3.Connection, row: sqlite3.Row) -> Mortgage:
    terms = Mortgage(**dict(row), derived=None)
    terms.derived = _derive(db, terms)
    return terms


@router.get("/mortgage")
def get_mortgage(db: Db) -> Mortgage | None:
    row = effective_row(db, "mortgage", _COLUMNS)
    return _mortgage(db, row) if row else None


@router.post("/mortgage", status_code=201)
def create_mortgage(terms: MortgageCreate, db: Db) -> Mortgage:
    account = db.execute(
        "SELECT is_liability, active FROM account WHERE id = ?", (terms.account_id,)
    ).fetchone()
    if account is None:
        raise HTTPException(status_code=404, detail="account not found")
    if not account["is_liability"]:
        raise HTTPException(status_code=422, detail="mortgage terms need a liability account")
    if not account["active"]:
        raise HTTPException(status_code=422, detail="account is not active")
    cursor = db.execute(
        "INSERT INTO mortgage (effective_date, account_id, annual_rate, monthly_pi,"
        " monthly_extra, monthly_escrow) VALUES (?, ?, ?, ?, ?, ?)",
        (
            terms.effective_date.isoformat(),
            terms.account_id,
            terms.annual_rate,
            terms.monthly_pi,
            terms.monthly_extra,
            terms.monthly_escrow,
        ),
    )
    db.commit()
    row = db.execute(
        f"SELECT {_COLUMNS} FROM mortgage WHERE id = ?", (cursor.lastrowid,)
    ).fetchone()
    return _mortgage(db, row)
