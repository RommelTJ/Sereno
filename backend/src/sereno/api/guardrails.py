"""The guardrails slice: the Guyton-Klinger engine fed by live balances
and the effective spend plan.

Guardrails are a monitoring tool — given what was actually spent and
what the portfolio is actually worth, am I on track? — so the default
numerator is the trailing twelve complete months of actual spending,
not the plan's annual target. Funding source is deliberately ignored:
money that left the household counts whether it came from income, a
cash buffer, or a portfolio sale, which keeps the measure continuous
across a buffer-to-portfolio transition where literal withdrawals
would read 0% and then spike. Composition: discretionary spend plus
fund outflows, never fund contributions — contributions are the
smoothed plan, outflows the realisation, and counting both would
double-count the same dollar. Short of twelve complete months of
history the figure is annualized from the months that exist — the
spending over them ÷ months × 12, the same composition — because a
plan five months in and spending well above its target must not read
as on target for another seven; one large fund-paid purchase carries
such a figure, an honest reading of money that left, and it fades as
the window fills. Below three complete months the target stands in:
one or two months times twelve is too noisy to act on. spend_source
names which of the three it is and spend_months how much history
backs it. ?spend= tests a what-if level.

The denominator excludes non-investable accounts on purpose, not as an
artifact of flags: sinking-fund cash is an earmarked obligation, not a
retirement asset, so a buffer set aside for near-term spending never
counts as backing that spending — which also means depleting it moves
neither term, by design. A consequence of the trailing numerator: the
raise/cut trigger portfolios (spend ÷ rail) drift as actual spending
moves instead of standing still; the twelve-month window damps this,
and it is expected, not a bug.

The bridge block is a second guardrail beside that one, for the
question the rate cannot answer before the retirement accounts unlock:
does the money reachable today last until they do? Its denominator is
the opposite of investable on both counts. It leaves out every account
with an access_age, since locked money cannot fund the bridge, and it
counts cash, since the bridge is a liquidity measure and the same
earmarked cash is what pays for the spending it is earmarked for. Its
numerator looks forward instead of back: the spending due from today
through the last year before the first gate opens, summed at zero real
growth on the forecast's own year axis — the unlock year is the one in
which the forecast first lets the bucket be drawn. Each of those years
takes its amount from the saved spend bands, falling back to the
plan's target, so a cost the schedule dates into the future — health
premiums once employer cover ends — is counted today instead of after
it has been paid for a year. Coverage is reported at two levels: that
plan, and the floor — the plan's floor_annual, or the mandatory
envelopes' planned amounts × 12 when none was entered — because below
the floor's own need a spending cut no longer fixes the bridge. A
?spend= what-if reads here as it does in the forecast — live at this
overall level — so the whole schedule scales by spend over the plan's
target; the floor is not a spending choice and stays put. With mortgage
terms and an inflation assumption on file, the need charges the
mortgage as the forecast does: P&I plus extra principal is a fixed
nominal payment, so its share of each year's spending is deflated for
that year and ends at the payoff, while the rest stays in today's
dollars — the same rule about which levels contain the payment, and
mortgage_adjustment says it was applied. The floor is a level that
contains the payment too, so its need is charged the same way. Null when no
bucket is gated, and once the first gate has opened. binding names
whichever of the two guardrails reads stricter, so neither screen has
to rank zones itself.

Null until a spend plan with an initial rate and at least one balance
month exist — the frontend shows an empty state, matching the config
GETs.
"""

import math
import sqlite3
from collections.abc import Callable
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from sereno.api.config import AnchorMode, SpendPlan, get_assumptions, get_spend_plan
from sereno.api.mortgage import MortgageAdjustment, MortgageModel, mortgage_model
from sereno.api.sourcing import current_age, first_unlock_age, load_buckets
from sereno.api.spend_bands import effective_schedule
from sereno.db.connection import get_db
from sereno.engine.guardrails import (
    Binding,
    BridgeZone,
    Zone,
    binding_guardrail,
    bridge_need,
    evaluate_bridge,
    evaluate_guardrails,
)
from sereno.money import to_dollars

router = APIRouter()

Db = Annotated[sqlite3.Connection, Depends(get_db)]

Spend = Annotated[float | None, Query(gt=0)]

TRAILING_MONTHS = 12

# The fewest complete months worth annualizing.
MIN_ANNUALIZE_MONTHS = 3

SpendBasis = Literal["actual", "annualized", "target"]


class Bridge(BaseModel):
    accessible: float
    # The earliest gate on the caller's age axis, the calendar year the
    # forecast first draws it, and the years of spending still ahead of
    # it — the current year counted by its months not yet complete.
    first_unlock_age: float
    unlock_year: int
    years_to_unlock: float
    need: float
    coverage: float
    # The floor level: the annual amount, where it came from, and the
    # same need and coverage measured at it. All null when the plan has
    # no floor and no envelope is marked mandatory.
    floor: float | None
    floor_source: Literal["plan", "mandatory"] | None
    floor_need: float | None
    floor_coverage: float | None
    raise_coverage: float
    cut_coverage: float
    zone: BridgeZone
    # The accessible-asset levels where the zone flips — for
    # trigger_year only. The need falls every year as the unlock
    # approaches, so these are never permanent safe levels.
    raise_trigger: float
    cut_trigger: float
    floor_trigger: float | None
    trigger_year: int
    # Set when the need charged the mortgage as a fixed payment —
    # eroding with inflation, ending at the payoff — instead of as part
    # of a level held flat. Null when it did not.
    mortgage_adjustment: MortgageAdjustment | None


class Guardrails(BaseModel):
    investable: float
    spend: float
    annual_target: float
    spend_source: SpendBasis | Literal["what_if"]
    spend_months: int
    drawdown_start: date | None
    rate: float
    # The anchor in force, and where it came from: entered_rate is the
    # hand-set rate, stamped_rate the one a drawdown stamp replaced it
    # with — null unless a stamp is the row in force.
    initial_rate: float
    anchor_mode: AnchorMode
    entered_rate: float | None
    stamped_rate: float | None
    band: float
    lower: float
    upper: float
    zone: Zone
    raise_trigger: float
    cut_trigger: float
    four_percent_spend: float
    bridge: Bridge | None
    # Whichever of the two reads stricter; null when they agree or
    # there is no bridge.
    binding: Binding | None


# Cash the withdrawal tiers do not already hold: active, unlocked asset
# accounts of a cash kind, each at its newest balance row from any
# month — the reading the sourcing buckets take, so the two halves of
# accessible are measured the same way.
_ACCESSIBLE_CASH = """
    SELECT COALESCE(SUM(b.balance_usd), 0)
    FROM account a
    JOIN (
        SELECT account_id, balance_usd, ROW_NUMBER() OVER (
            PARTITION BY account_id ORDER BY as_of_date DESC, id DESC
        ) AS rn
        FROM balance_entry
    ) b ON b.account_id = a.id AND b.rn = 1
    WHERE a.kind IN ('cash', 'cash_plus') AND a.active = 1 AND a.is_liability = 0
      AND a.access_age IS NULL AND a.withdrawal_priority IS NULL
"""


# A year of the spending that cannot be cut: every active mandatory
# envelope at its plan in force this month. Cents, like the plans.
_MANDATORY_MONTHLY = """
    SELECT COALESCE(SUM((
        SELECT p.planned FROM category_plan p
        WHERE p.category_id = c.id AND p.effective_month <= ?
        ORDER BY p.effective_month DESC, p.id DESC LIMIT 1
    )), 0)
    FROM category c
    WHERE c.is_mandatory = 1 AND c.active = 1
"""


def _latest_investable(db: sqlite3.Connection, on_or_before: str | None = None) -> float | None:
    """The latest v_net_worth month's investable total, optionally capped
    at a month — the portfolio as it stood then, carry-forward included."""
    row = db.execute(
        "SELECT investable FROM v_net_worth WHERE month <= ? ORDER BY month DESC LIMIT 1",
        (on_or_before or "9999-12",),
    ).fetchone()
    return to_dollars(row["investable"]) if row else None


def _month_str(anchor: date, months_back: int) -> str:
    """'YYYY-MM' for the month months_back before the anchor's month."""
    total = anchor.year * 12 + anchor.month - 1 - months_back
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def _month_index(month: str) -> int:
    year, mon = month.split("-")
    return int(year) * 12 + int(mon) - 1


def _months_available(db: sqlite3.Connection, current_month: str) -> int:
    """Complete months of spending history before current_month, from
    data-start (the first logged expense's budget month, the budget-year
    rule), capped at the window size. The in-progress month never counts:
    it undercounts until it closes."""
    data_start = db.execute("SELECT MIN(budget_month) FROM expense_line").fetchone()[0]
    if data_start is None or data_start >= current_month:
        return 0
    return min(TRAILING_MONTHS, _month_index(current_month) - _month_index(data_start))


def _trailing_spend(db: sqlite3.Connection, window_start: str, window_end: str) -> float:
    """Actual spending over [window_start, window_end): discretionary
    lines plus fund outflows, both keyed by budget month. Fund
    contributions live in fund_entry, which this sum never reads —
    the exclusion is structural. A month with no expense rows inside
    the window simply contributes nothing."""
    total = db.execute(
        "SELECT COALESCE(SUM(total_spent + fund_spent), 0) FROM v_budget_month"
        " WHERE month >= ? AND month < ?",
        (window_start, window_end),
    ).fetchone()[0]
    return to_dollars(total)


def _spend_basis(
    db: sqlite3.Connection, plan: SpendPlan, anchor: date
) -> tuple[float, SpendBasis, int]:
    """The default numerator as of the anchor date: trailing actual spend
    over the twelve complete months before the anchor's month once that
    much history exists; with at least three months, the spending over
    the months that do exist, annualized; the plan's annual target
    below that. The short window opens at data-start, so a covered
    month with nothing logged is a month of zero spending."""
    anchor_month = _month_str(anchor, 0)
    months = _months_available(db, anchor_month)
    if months >= TRAILING_MONTHS:
        window_start = _month_str(anchor, TRAILING_MONTHS)
        return _trailing_spend(db, window_start, anchor_month), "actual", months
    if months >= MIN_ANNUALIZE_MONTHS:
        spent = _trailing_spend(db, _month_str(anchor, months), anchor_month)
        return spent / months * TRAILING_MONTHS, "annualized", months
    return plan.annual_target, "target", months


def _stamp_initial_rate(db: sqlite3.Connection, plan: SpendPlan) -> SpendPlan:
    """Capture the anchor from actuals once real drawdown has begun: the
    first read on or after drawdown_start appends a stamped plan row whose
    initial_rate is the resolved rate *as of that date* — deterministic
    however late the server first looks — effective today, since a row
    backdated to drawdown_start would be shadowed by the plan row that
    scheduled it. Set once: the append is fenced on no stamped row since
    drawdown_start (atomically, so racing reads stamp a single row), and
    a later hand revision out-resolves the stamp by insertion order. With
    no balance month on or before drawdown_start yet, the stamp waits.
    A plan whose anchor_mode is fixed never stamps: the entered rate is
    the anchor for good, so a portfolio that fell on the way to drawdown
    still reads against the rate the plan was built on."""
    today = date.today()
    if plan.anchor_mode == "fixed":
        return plan
    if plan.drawdown_start is None or plan.drawdown_start > today:
        return plan
    start = plan.drawdown_start.isoformat()
    already = db.execute(
        "SELECT 1 FROM spend_plan WHERE initial_rate_stamped = 1 AND effective_date >= ?",
        (start,),
    ).fetchone()
    if already:
        return plan
    investable = _latest_investable(db, _month_str(plan.drawdown_start, 0))
    if not investable or investable <= 0:
        return plan
    spend, _, _ = _spend_basis(db, plan, plan.drawdown_start)
    # Every other setting is copied from the row being stamped, so a
    # stamp moves the anchor and nothing else — a column the copy left
    # out would silently reset to its default the day drawdown begins.
    db.execute(
        "INSERT INTO spend_plan (effective_date, annual_target, initial_rate,"
        " guardrail_band, drawdown_start, initial_rate_stamped, anchor_mode,"
        " floor_annual, bridge_raise_coverage, bridge_cut_coverage)"
        " SELECT ?, annual_target, ?, guardrail_band, drawdown_start, 1, anchor_mode,"
        " floor_annual, bridge_raise_coverage, bridge_cut_coverage"
        " FROM spend_plan WHERE id = ? AND NOT EXISTS"
        " (SELECT 1 FROM spend_plan WHERE initial_rate_stamped = 1 AND effective_date >= ?)",
        (today.isoformat(), spend / investable, plan.id, start),
    )
    db.commit()
    return get_spend_plan(db) or plan


def _anchor_rates(db: sqlite3.Connection, plan: SpendPlan) -> tuple[float | None, float | None]:
    """The (entered, stamped) rates behind the plan in force. A hand-set
    row is its own entered rate and carries no stamp. A stamped row
    reports its rate as the stamp, and the entered rate is the one the
    newest hand-set row would have resolved to — what the anchor was
    before the stamp moved it, null if no rate had been typed."""
    stamped = db.execute(
        "SELECT initial_rate_stamped FROM spend_plan WHERE id = ?", (plan.id,)
    ).fetchone()[0]
    if not stamped:
        return plan.initial_rate, None
    entered = db.execute(
        "SELECT initial_rate FROM spend_plan"
        " WHERE initial_rate_stamped = 0 AND effective_date <= ?"
        " ORDER BY effective_date DESC, id DESC LIMIT 1",
        (date.today().isoformat(),),
    ).fetchone()
    return (entered["initial_rate"] if entered else None), plan.initial_rate


def _planned_spend(
    db: sqlite3.Connection,
    plan: SpendPlan,
    spend: float | None,
    mortgage: MortgageModel | None,
) -> Callable[[int], float]:
    """What the plan spends in a calendar year, in today's dollars: the
    saved band covering it, else the annual target — the forecast's own
    rule for the schedule. A what-if spend is the forecast's too: the
    baseline becomes that level and every band scales by it over the
    target, so the schedule keeps its shape at another overall level.
    With a mortgage model the year's level is what that model charges
    for it — after the scaling, so a what-if never scales the payment."""
    schedule = effective_schedule(db)
    baseline = plan.annual_target if spend is None else spend
    factor = spend / plan.annual_target if spend is not None and plan.annual_target else 1.0

    def amount_for(year: int) -> float:
        for band in schedule:
            if band.start_year <= year and (band.end_year is None or year <= band.end_year):
                amount = band.annual_amount * factor
                if mortgage is None:
                    return amount
                return mortgage.charge(year, amount, band.start_year)
        return baseline if mortgage is None else mortgage.charge(year, baseline)

    return amount_for


def _floor(
    db: sqlite3.Connection, plan: SpendPlan, today: date
) -> tuple[float | None, Literal["plan", "mandatory"] | None]:
    """The annual floor and its source: the plan's own figure when one
    was entered — a household's floor may sit above its mandatory
    envelopes — else those envelopes' planned amounts × 12, which need
    no extra config. Neither means no floor."""
    if plan.floor_annual is not None:
        return plan.floor_annual, "plan"
    monthly = db.execute(_MANDATORY_MONTHLY, (_month_str(today, 0),)).fetchone()[0]
    if monthly > 0:
        return 12 * to_dollars(monthly), "mandatory"
    return None, None


def _bridge(db: sqlite3.Connection, plan: SpendPlan, spend: float | None) -> Bridge | None:
    """The bridge reading, or None when there is no bridge to cross:
    nothing is gated, the first gate has already opened, or no spending
    is due before it."""
    buckets = load_buckets(db)
    gate = first_unlock_age(buckets)
    if gate is None:
        return None
    today = date.today()
    unlock_year = today.year + math.ceil(gate) - current_age(today)
    if unlock_year <= today.year:
        return None
    # The bridge has no what-if rate of its own: the payment is
    # deflated by the stored assumption, or not adjusted at all.
    assumption = get_assumptions(db)
    mortgage = mortgage_model(db, assumption.inflation_pct if assumption else None)
    need = bridge_need(
        today=today,
        unlock_year=unlock_year,
        amount_for=_planned_spend(db, plan, spend, mortgage),
    )
    if need <= 0:
        return None
    floor, floor_source = _floor(db, plan, today)
    # The floor is one flat level, so its need is that level for the
    # same years — and it contains the payment like any level entered
    # while the mortgage is running, so the model charges it the same
    # way.
    floor_need = (
        bridge_need(
            today=today,
            unlock_year=unlock_year,
            amount_for=lambda year: mortgage.charge(year, floor) if mortgage else floor,
        )
        if floor is not None
        else None
    )
    ungated = sum(bucket.balance for bucket in buckets if bucket.access_age is None)
    accessible = ungated + to_dollars(db.execute(_ACCESSIBLE_CASH).fetchone()[0])
    decision = evaluate_bridge(
        accessible=accessible,
        need=need,
        floor_need=floor_need,
        raise_coverage=plan.bridge_raise_coverage,
        cut_coverage=plan.bridge_cut_coverage,
    )
    return Bridge(
        accessible=accessible,
        first_unlock_age=gate,
        unlock_year=unlock_year,
        years_to_unlock=unlock_year - today.year - (today.month - 1) / 12,
        need=need,
        coverage=decision.coverage,
        floor=floor,
        floor_source=floor_source,
        floor_need=floor_need,
        floor_coverage=decision.floor_coverage,
        raise_coverage=plan.bridge_raise_coverage,
        cut_coverage=plan.bridge_cut_coverage,
        zone=decision.zone,
        raise_trigger=decision.raise_trigger,
        cut_trigger=decision.cut_trigger,
        floor_trigger=decision.floor_trigger,
        trigger_year=today.year,
        mortgage_adjustment=mortgage.adjustment if mortgage else None,
    )


@router.get("/guardrails")
def get_guardrails(db: Db, spend: Spend = None) -> Guardrails | None:
    plan = get_spend_plan(db)
    if plan is None:
        return None
    plan = _stamp_initial_rate(db, plan)
    if plan.initial_rate is None:
        return None
    investable = _latest_investable(db)
    if not investable or investable <= 0:
        return None
    resolved_spend, basis, spend_months = _spend_basis(db, plan, date.today())
    source: SpendBasis | Literal["what_if"] = basis
    if spend is not None:
        tested_spend, source = spend, "what_if"
    else:
        tested_spend = resolved_spend
    entered_rate, stamped_rate = _anchor_rates(db, plan)
    bridge = _bridge(db, plan, spend)
    decision = evaluate_guardrails(
        spend=tested_spend,
        investable=investable,
        initial_rate=plan.initial_rate,
        band=plan.guardrail_band,
    )
    return Guardrails(
        investable=investable,
        spend=tested_spend,
        annual_target=plan.annual_target,
        spend_source=source,
        spend_months=spend_months,
        drawdown_start=plan.drawdown_start,
        rate=decision.rate,
        initial_rate=plan.initial_rate,
        anchor_mode=plan.anchor_mode,
        entered_rate=entered_rate,
        stamped_rate=stamped_rate,
        band=plan.guardrail_band,
        lower=decision.lower,
        upper=decision.upper,
        zone=decision.zone,
        raise_trigger=decision.raise_trigger,
        cut_trigger=decision.cut_trigger,
        four_percent_spend=0.04 * investable,
        bridge=bridge,
        binding=binding_guardrail(decision.zone, bridge.zone if bridge else None),
    )
