"""The planning-config slice: effective-dated settings the Plan engines read.

Config rows are append-only; each GET resolves the effective row — the
latest effective_date on or before today, ties broken by insertion order —
the same rule category_plan uses for envelopes. tax_param is keyed by
tax_year instead, so its GET returns every year.
"""

import json
import sqlite3
from datetime import date
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from sereno.db.connection import get_db

router = APIRouter()

Db = Annotated[sqlite3.Connection, Depends(get_db)]


class Assumption(BaseModel):
    id: int
    effective_date: date
    return_pct: float
    inflation_pct: float
    eth_growth_pct: float | None
    # Applied to the staked balance each simulated year; null models no
    # staking income at all.
    staking_yield_pct: float | None


# How the Guyton-Klinger anchor behaves once drawdown begins: fixed keeps
# the entered initial_rate for good; stamp_at_drawdown replaces it with
# the actual rate as of drawdown_start, the first time guardrails are
# read on or after that date.
AnchorMode = Literal["fixed", "stamp_at_drawdown"]


class SpendPlan(BaseModel):
    id: int
    effective_date: date
    annual_target: float
    initial_rate: float | None
    guardrail_band: float
    # The effective-dated moment real drawdown begins, set once — staged
    # ahead of the date; NULL means drawdown has not been scheduled.
    drawdown_start: date | None
    anchor_mode: AnchorMode
    # The bridge guardrail's settings: the annual spending the household
    # cannot go below (null = the mandatory envelopes stand in), and the
    # accessible ÷ need levels above and below which its zone flips.
    floor_annual: float | None
    bridge_raise_coverage: float
    bridge_cut_coverage: float


class SocialSecurity(BaseModel):
    id: int
    person: Literal["you", "spouse"]
    effective_date: date
    start_age: float
    monthly_amount: float


class AssumptionCreate(BaseModel):
    effective_date: date
    return_pct: float
    inflation_pct: float
    eth_growth_pct: float | None = None
    staking_yield_pct: float | None = None


class SpendPlanCreate(BaseModel):
    effective_date: date
    annual_target: float
    initial_rate: float | None = None
    guardrail_band: float = 0.20
    drawdown_start: date | None = None
    anchor_mode: AnchorMode = "stamp_at_drawdown"
    floor_annual: float | None = Field(default=None, gt=0)
    bridge_raise_coverage: float = Field(default=1.5, gt=0)
    bridge_cut_coverage: float = Field(default=1.0, gt=0)

    @model_validator(mode="after")
    def _thresholds_leave_a_hold_zone(self) -> Self:
        if self.bridge_cut_coverage > self.bridge_raise_coverage:
            raise ValueError("bridge_cut_coverage cannot exceed bridge_raise_coverage")
        return self


class SocialSecurityCreate(BaseModel):
    person: Literal["you", "spouse"]
    effective_date: date
    start_age: float
    monthly_amount: float


class Bracket(BaseModel):
    rate: float
    upto: float | None


# How the year's state prices the portfolio: CA_ordinary walks ordinary
# income plus realized gains up state_brackets; NONE is a state with no
# income tax. The engine branches on the value, so the API admits only
# the spellings it can price.
StateTreatment = Literal["CA_ordinary", "NONE"]


class TaxParam(BaseModel):
    tax_year: int
    filing_status: str
    ltcg_0_ceiling: float
    ltcg_15_ceiling: float | None
    niit_rate: float
    niit_threshold: float | None
    state_treatment: StateTreatment
    std_deduction: float | None
    ordinary_brackets: list[Bracket] | None
    # The state schedule: null means none entered — the engines model
    # no state tax and the responses say so — not a zero-rate state.
    state_brackets: list[Bracket] | None
    state_std_deduction: float | None
    state_exemption_credit: float | None


class TaxParamUpdate(BaseModel):
    """A year's revision (CPA reconciliation). Defaults mirror the schema:
    MFJ, 3.8% NIIT, CA taxes gains as ordinary."""

    filing_status: str = "MFJ"
    ltcg_0_ceiling: float
    ltcg_15_ceiling: float | None = None
    niit_rate: float = 0.038
    niit_threshold: float | None = None
    state_treatment: StateTreatment = "CA_ordinary"
    std_deduction: float | None = None
    ordinary_brackets: list[Bracket] | None = None
    state_brackets: list[Bracket] | None = None
    state_std_deduction: float | None = None
    state_exemption_credit: float | None = None


class TaxParamCreate(TaxParamUpdate):
    tax_year: int


_SOCIAL_SECURITY_QUERY = (
    "SELECT id, person, effective_date, start_age, monthly_amount FROM ("
    "  SELECT s.*, ROW_NUMBER() OVER ("
    "    PARTITION BY person ORDER BY effective_date DESC, id DESC) AS rn"
    "  FROM social_security s WHERE effective_date <= ?)"
    " WHERE rn = 1 ORDER BY person = 'you' DESC"
)

_SPEND_PLAN_COLUMNS = (
    "id, effective_date, annual_target, initial_rate, guardrail_band, drawdown_start,"
    " anchor_mode, floor_annual, bridge_raise_coverage, bridge_cut_coverage"
)

_TAX_PARAM_COLUMNS = (
    "tax_year, filing_status, ltcg_0_ceiling, ltcg_15_ceiling, niit_rate,"
    " niit_threshold, state_treatment, std_deduction, ordinary_brackets,"
    " state_brackets, state_std_deduction, state_exemption_credit"
)


def effective_row(db: sqlite3.Connection, table: str, columns: str) -> sqlite3.Row | None:
    return db.execute(
        f"SELECT {columns} FROM {table} WHERE effective_date <= ?"
        " ORDER BY effective_date DESC, id DESC LIMIT 1",
        (date.today().isoformat(),),
    ).fetchone()


def _tax_param(row: sqlite3.Row) -> TaxParam:
    fields = dict(row)
    ordinary = fields.pop("ordinary_brackets")
    state = fields.pop("state_brackets")
    return TaxParam(
        **fields,
        ordinary_brackets=json.loads(ordinary) if ordinary is not None else None,
        state_brackets=json.loads(state) if state is not None else None,
    )


def _brackets_json(brackets: list[Bracket] | None) -> str | None:
    return json.dumps([b.model_dump() for b in brackets]) if brackets is not None else None


@router.get("/assumptions")
def get_assumptions(db: Db) -> Assumption | None:
    row = effective_row(
        db,
        "assumption",
        "id, effective_date, return_pct, inflation_pct, eth_growth_pct, staking_yield_pct",
    )
    return Assumption(**dict(row)) if row else None


@router.get("/spend-plan")
def get_spend_plan(db: Db) -> SpendPlan | None:
    row = effective_row(db, "spend_plan", _SPEND_PLAN_COLUMNS)
    return SpendPlan(**dict(row)) if row else None


@router.get("/social-security")
def get_social_security(db: Db) -> list[SocialSecurity]:
    rows = db.execute(_SOCIAL_SECURITY_QUERY, (date.today().isoformat(),))
    return [SocialSecurity(**dict(row)) for row in rows]


@router.get("/tax-params")
def list_tax_params(db: Db) -> list[TaxParam]:
    rows = db.execute(f"SELECT {_TAX_PARAM_COLUMNS} FROM tax_param ORDER BY tax_year")
    return [_tax_param(row) for row in rows]


@router.post("/assumptions", status_code=201)
def create_assumption(assumption: AssumptionCreate, db: Db) -> Assumption:
    cursor = db.execute(
        "INSERT INTO assumption"
        " (effective_date, return_pct, inflation_pct, eth_growth_pct, staking_yield_pct)"
        " VALUES (?, ?, ?, ?, ?)",
        (
            assumption.effective_date.isoformat(),
            assumption.return_pct,
            assumption.inflation_pct,
            assumption.eth_growth_pct,
            assumption.staking_yield_pct,
        ),
    )
    db.commit()
    row = db.execute(
        "SELECT id, effective_date, return_pct, inflation_pct, eth_growth_pct,"
        " staking_yield_pct FROM assumption WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return Assumption(**dict(row))


@router.post("/spend-plan", status_code=201)
def create_spend_plan(plan: SpendPlanCreate, db: Db) -> SpendPlan:
    cursor = db.execute(
        "INSERT INTO spend_plan (effective_date, annual_target, initial_rate,"
        " guardrail_band, drawdown_start, anchor_mode, floor_annual,"
        " bridge_raise_coverage, bridge_cut_coverage)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            plan.effective_date.isoformat(),
            plan.annual_target,
            plan.initial_rate,
            plan.guardrail_band,
            plan.drawdown_start.isoformat() if plan.drawdown_start else None,
            plan.anchor_mode,
            plan.floor_annual,
            plan.bridge_raise_coverage,
            plan.bridge_cut_coverage,
        ),
    )
    db.commit()
    row = db.execute(
        f"SELECT {_SPEND_PLAN_COLUMNS} FROM spend_plan WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return SpendPlan(**dict(row))


@router.post("/social-security", status_code=201)
def create_social_security(entry: SocialSecurityCreate, db: Db) -> SocialSecurity:
    cursor = db.execute(
        "INSERT INTO social_security (person, effective_date, start_age, monthly_amount)"
        " VALUES (?, ?, ?, ?)",
        (
            entry.person,
            entry.effective_date.isoformat(),
            entry.start_age,
            entry.monthly_amount,
        ),
    )
    db.commit()
    row = db.execute(
        "SELECT id, person, effective_date, start_age, monthly_amount"
        " FROM social_security WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return SocialSecurity(**dict(row))


@router.post("/tax-params", status_code=201)
def create_tax_param(param: TaxParamCreate, db: Db) -> TaxParam:
    brackets = param.ordinary_brackets
    try:
        db.execute(
            "INSERT INTO tax_param (tax_year, filing_status, ltcg_0_ceiling, ltcg_15_ceiling,"
            " niit_rate, niit_threshold, state_treatment, std_deduction, ordinary_brackets,"
            " state_brackets, state_std_deduction, state_exemption_credit)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                param.tax_year,
                param.filing_status,
                param.ltcg_0_ceiling,
                param.ltcg_15_ceiling,
                param.niit_rate,
                param.niit_threshold,
                param.state_treatment,
                param.std_deduction,
                _brackets_json(brackets),
                _brackets_json(param.state_brackets),
                param.state_std_deduction,
                param.state_exemption_credit,
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail=f"tax year {param.tax_year} exists") from exc
    db.commit()
    row = db.execute(
        f"SELECT {_TAX_PARAM_COLUMNS} FROM tax_param WHERE tax_year = ?",
        (param.tax_year,),
    ).fetchone()
    return _tax_param(row)


@router.put("/tax-params/{tax_year}")
def update_tax_param(tax_year: int, param: TaxParamUpdate, db: Db) -> TaxParam:
    """Replace a year's row in place — the one config table keyed by year,
    so a CPA reconciliation is a revision, not an append."""
    cursor = db.execute(
        "UPDATE tax_param SET filing_status = ?, ltcg_0_ceiling = ?, ltcg_15_ceiling = ?,"
        " niit_rate = ?, niit_threshold = ?, state_treatment = ?, std_deduction = ?,"
        " ordinary_brackets = ?, state_brackets = ?, state_std_deduction = ?,"
        " state_exemption_credit = ? WHERE tax_year = ?",
        (
            param.filing_status,
            param.ltcg_0_ceiling,
            param.ltcg_15_ceiling,
            param.niit_rate,
            param.niit_threshold,
            param.state_treatment,
            param.std_deduction,
            _brackets_json(param.ordinary_brackets),
            _brackets_json(param.state_brackets),
            param.state_std_deduction,
            param.state_exemption_credit,
            tax_year,
        ),
    )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail=f"tax year {tax_year} not found")
    db.commit()
    row = db.execute(
        f"SELECT {_TAX_PARAM_COLUMNS} FROM tax_param WHERE tax_year = ?", (tax_year,)
    ).fetchone()
    return _tax_param(row)
