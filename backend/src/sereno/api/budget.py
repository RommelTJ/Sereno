"""Budget facts: categories with planned envelopes, append-only expense and
income entry, and the computed budget month powering Safe-to-spend.

The Safe-to-spend baseline is funded_in from v_budget_month — the sum of the
month's stored income events. It moves only when a funding row is appended,
never when spending lands, so safe_to_spend = funded_in − fund_contributions
− total_spent: total_spent counts only discretionary lines (fund-funded
spending was paid from parked money and never lowers the headline), and
fund_contributions is the month's automatic monthly-plan funding plus its
one-time top-ups — money moved into a fund is parked, so it stops being
spendable the moment it lands, and a release's negative contribution makes
it spendable again.
"""

import sqlite3
from datetime import date, datetime
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, PositiveFloat, StringConstraints, model_validator

from sereno.api.funds import apply_monthly_plans
from sereno.db.connection import get_db
from sereno.money import to_cents, to_dollars

router = APIRouter()

Db = Annotated[sqlite3.Connection, Depends(get_db)]
Month = Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")]


def _current_month() -> str:
    return date.today().strftime("%Y-%m")


class Category(BaseModel):
    id: int
    name: str
    emoji: str | None
    is_mandatory: bool
    planned: float


class CategoryCreate(BaseModel):
    """effective_month dates the initial plan row; it defaults to the current
    month. planned may be 0 — an envelope can exist before it's funded.
    is_mandatory marks spend that can't be cut (Groceries, Mortgage…) — the
    axis the budget report splits real spending on."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    emoji: str | None = None
    planned: float = Field(ge=0)
    effective_month: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    is_mandatory: bool = False


class CategoryUpdate(BaseModel):
    """The rename body — name, emoji, and the mandatory flag replace the
    stored values (a null or omitted emoji clears it; an omitted flag
    reads false). planned stays on the /plan endpoint."""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    emoji: str | None = None
    is_mandatory: bool = False


class CategoryPlanCreate(BaseModel):
    planned: float = Field(ge=0)
    effective_month: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")


class CategoryPlan(BaseModel):
    id: int
    category_id: int
    effective_month: str
    planned: float


class ExpenseCreate(BaseModel):
    """budget_month defaults to the txn's month; pass a later month to prepay
    (June pay funds July). fund_id goes with funded_from='fund', never alone.
    pending marks a provisional amount to true up after it settles — a feed
    reminder that never excludes the row from the math."""

    txn_date: date
    budget_month: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    category_id: int | None = None
    amount: PositiveFloat
    is_fixed: bool = False
    funded_from: Literal["discretionary", "fund"] = "discretionary"
    fund_id: int | None = None
    account_id: int | None = None
    note: str | None = None
    pending: bool = False

    @model_validator(mode="after")
    def fund_id_iff_fund_spending(self) -> Self:
        if (self.funded_from == "fund") != (self.fund_id is not None):
            raise ValueError("funded_from='fund' and fund_id go together")
        return self


class Expense(BaseModel):
    id: int
    txn_date: date
    budget_month: str
    category_id: int | None
    amount: float
    is_fixed: bool
    funded_from: str
    fund_id: int | None
    account_id: int | None
    note: str | None
    pending: bool
    created_at: datetime


class IncomeCreate(BaseModel):
    """budget_month is the month this inflow funds; it defaults to the txn's
    month — the prepay pattern passes the next month (June pay funds July).
    source_label is the row's display title ("Spouse paycheck") — the context
    the source enum can't carry — leaving note to be a true note. pending
    marks a provisional amount to true up after it settles. drawn_from_fund_id
    names the sinking fund the inflow came out of: the paired 'spend' fund
    entry appends alongside the row, so funding a month from a fund is one
    action instead of an income row plus a hand-entered correction."""

    txn_date: date
    budget_month: str | None = Field(None, pattern=r"^\d{4}-\d{2}$")
    source: Literal["paycheck", "transfer_in", "staking", "dividend", "interest", "soc_sec"]
    amount: PositiveFloat
    tax_treatment: Literal["ORDINARY", "LTCG", "TAX_FREE"] | None = None
    account_id: int | None = None
    source_label: str | None = None
    note: str | None = None
    pending: bool = False
    drawn_from_fund_id: int | None = None


class Income(BaseModel):
    id: int
    txn_date: date
    budget_month: str
    source: str
    amount: float
    tax_treatment: str | None
    account_id: int | None
    source_label: str | None
    note: str | None
    pending: bool
    drawn_from_fund_id: int | None
    created_at: datetime


class Envelope(BaseModel):
    """modified_seq ranks the envelope's last expense change within the
    month — a counter that rises with every add, edit, or delete of a
    discretionary line, so larger is more recent; null means untouched
    this month. The list itself stays in settings order: the reorder is
    the client's envelopes card's alone."""

    id: int
    name: str
    emoji: str | None
    planned: float
    spent: float
    remaining: float
    modified_seq: int | None


class ActivityItem(BaseModel):
    """Rows carry every column their edit form pre-fills — the feed is the
    only read, so a tap costs no GET-by-id round trip. Expense rows carry
    the first six extras, income rows budget_month / tax_treatment /
    account_id plus the drawn fund in fund_id, both the pending flag
    behind the feed's ⚠️; fund rows (no edit affordance) carry all-null
    extras."""

    type: Literal["expense", "income", "fund"]
    id: int
    txn_date: date
    amount: float
    category: str | None
    source: str | None
    source_label: str | None
    note: str | None
    category_id: int | None
    funded_from: str | None
    fund_id: int | None
    account_id: int | None
    is_fixed: bool | None
    budget_month: str | None
    tax_treatment: str | None
    pending: bool | None


class BudgetMonth(BaseModel):
    """rollover_assigned sums the month's 'rollover' fund entries — last
    month's leftover being given a job. It never joins the safe-to-spend
    subtraction: the client computes the unassigned leftover as the
    previous month's safe_to_spend minus this total.

    envelopes_reserved is what the envelopes with room left are still
    expected to take — each one's planned − spent, floored at zero, so an
    overspent envelope reserves nothing and never offsets another's room.
    free_after_envelopes is safe_to_spend minus that: what a one-off
    purchase can use without eating into the month's remaining plans."""

    month: str
    baseline: float
    fund_contributions: float
    rollover_assigned: float
    total_spent: float
    safe_to_spend: float
    envelopes_reserved: float
    free_after_envelopes: float
    categories: list[Envelope]
    activity: list[ActivityItem]


class BudgetYearMonth(BaseModel):
    month: str
    planned: float | None
    mandatory: float | None
    discretionary: float | None
    actual: float | None
    fund_plan: float | None
    fund_spent: float | None
    variance: float | None
    cumulative_variance: float | None
    funds_in: float | None
    funds_out: float | None
    provisional: bool


class BudgetYear(BaseModel):
    year: int
    data_start: str | None
    months: list[BudgetYearMonth]


def _require(db: sqlite3.Connection, table: str, row_id: int | None, label: str) -> None:
    if row_id is None:
        return
    if db.execute(f"SELECT 1 FROM {table} WHERE id = ?", (row_id,)).fetchone() is None:  # noqa: S608
        raise HTTPException(status_code=404, detail=f"{label} not found")


def _category(db: sqlite3.Connection, category_id: int, month: str) -> Category:
    row = db.execute(
        "SELECT c.id, c.name, c.emoji, c.is_mandatory,"
        " COALESCE((SELECT p.planned FROM category_plan p"
        "           WHERE p.category_id = c.id AND p.effective_month <= ?"
        "           ORDER BY p.effective_month DESC, p.id DESC LIMIT 1), 0) AS planned"
        " FROM category c WHERE c.id = ?",
        (month, category_id),
    ).fetchone()
    return Category(**(dict(row) | {"planned": to_dollars(row["planned"])}))


@router.get("/categories")
def list_categories(db: Db, month: Month = None) -> list[Category]:
    rows = db.execute(
        "SELECT c.id, c.name, c.emoji, c.is_mandatory,"
        " COALESCE((SELECT p.planned FROM category_plan p"
        "           WHERE p.category_id = c.id AND p.effective_month <= ?"
        "           ORDER BY p.effective_month DESC, p.id DESC LIMIT 1), 0) AS planned"
        " FROM category c WHERE c.active = 1 ORDER BY c.sort_order, c.id",
        (month or _current_month(),),
    )
    return [Category(**(dict(row) | {"planned": to_dollars(row["planned"])})) for row in rows]


@router.post("/categories", status_code=201)
def create_category(category: CategoryCreate, db: Db) -> Category:
    duplicate = db.execute(
        "SELECT 1 FROM category WHERE active = 1 AND LOWER(name) = LOWER(?)",
        (category.name,),
    ).fetchone()
    if duplicate:
        raise HTTPException(status_code=409, detail=f"category {category.name!r} exists")
    cursor = db.execute(
        "INSERT INTO category (name, emoji, is_mandatory, sort_order)"
        " VALUES (?, ?, ?, (SELECT COALESCE(MAX(sort_order), 0) + 1 FROM category))",
        (category.name, category.emoji, category.is_mandatory),
    )
    category_id = cursor.lastrowid
    db.execute(
        "INSERT INTO category_plan (category_id, effective_month, planned) VALUES (?, ?, ?)",
        (category_id, category.effective_month or _current_month(), to_cents(category.planned)),
    )
    db.commit()
    row = db.execute(
        "SELECT id, name, emoji, is_mandatory FROM category WHERE id = ?", (category_id,)
    ).fetchone()
    return Category(**dict(row), planned=category.planned)


class CategoryOrder(BaseModel):
    """The complete ordered list of active category ids — total, so a partial
    update can never interleave two reorders."""

    ids: list[int]


@router.put("/categories/order")
def reorder_categories(order: CategoryOrder, db: Db) -> list[Category]:
    """Persists a user-defined envelope order: position in the list becomes
    sort_order (1-based). Declared before /categories/{category_id} so
    "order" is never parsed as a category id. Archived categories keep their
    stale sort_order — they never render in an ordered surface."""
    active_ids = {row["id"] for row in db.execute("SELECT id FROM category WHERE active = 1")}
    if len(order.ids) != len(active_ids) or set(order.ids) != active_ids:
        raise HTTPException(status_code=422, detail="ids must be exactly the active category ids")
    db.executemany(
        "UPDATE category SET sort_order = ? WHERE id = ?",
        list(enumerate(order.ids, start=1)),
    )
    db.commit()
    return list_categories(db, None)


@router.put("/categories/{category_id}")
def update_category(category_id: int, update: CategoryUpdate, db: Db) -> Category:
    """Renames the dimension row in place — category is a dimension, not a
    fact, so its identity fields are mutable; plans and expense lines keep
    their history untouched."""
    _require(db, "category", category_id, "category")
    duplicate = db.execute(
        "SELECT 1 FROM category WHERE active = 1 AND LOWER(name) = LOWER(?) AND id != ?",
        (update.name, category_id),
    ).fetchone()
    if duplicate:
        raise HTTPException(status_code=409, detail=f"category {update.name!r} exists")
    db.execute(
        "UPDATE category SET name = ?, emoji = ?, is_mandatory = ? WHERE id = ?",
        (update.name, update.emoji, update.is_mandatory, category_id),
    )
    db.commit()
    return _category(db, category_id, _current_month())


@router.post("/categories/{category_id}/archive")
def archive_category(category_id: int, db: Db) -> Category:
    """Soft remove, like account deactivation: the envelope drops out of
    listings and the budget month, but its plans and expense lines keep
    counting in history, and its name frees up for reuse. No hard delete."""
    _require(db, "category", category_id, "category")
    db.execute("UPDATE category SET active = 0 WHERE id = ?", (category_id,))
    db.commit()
    return _category(db, category_id, _current_month())


@router.post("/categories/{category_id}/plan", status_code=201)
def create_category_plan(category_id: int, plan: CategoryPlanCreate, db: Db) -> CategoryPlan:
    """Appends a new effective-dated plan row — revisions never update in
    place; the latest row per month wins, like every config table."""
    _require(db, "category", category_id, "category")
    cursor = db.execute(
        "INSERT INTO category_plan (category_id, effective_month, planned) VALUES (?, ?, ?)",
        (category_id, plan.effective_month or _current_month(), to_cents(plan.planned)),
    )
    db.commit()
    row = db.execute(
        "SELECT id, category_id, effective_month, planned FROM category_plan WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return CategoryPlan(**(dict(row) | {"planned": to_dollars(row["planned"])}))


def _balance_as_of(db: sqlite3.Connection, fund_id: int, as_of: date) -> int:
    """The fund's stored balance as of a date, in cents like everything
    below: the draw-down guards compare and recompute in integers, so
    spending a fund down to exactly its displayed balance can never miss
    by a float fraction."""
    return db.execute(
        "SELECT COALESCE((SELECT e.balance FROM fund_entry e"
        "                 WHERE e.fund_id = ? AND e.as_of_date <= ?"
        "                 ORDER BY e.as_of_date DESC, e.id DESC LIMIT 1), 0)",
        (fund_id, as_of.isoformat()),
    ).fetchone()[0]


def _spendable(db: sqlite3.Connection, fund_id: int, as_of: date) -> int:
    """What a draw dated as_of can take without any snapshot going
    negative: the lowest balance from that date onward, since a draw
    shifts every later snapshot too (see _append_spend_entry)."""
    (lowest,) = db.execute(
        "SELECT MIN(balance) FROM fund_entry WHERE fund_id = ? AND as_of_date > ?",
        (fund_id, as_of.isoformat()),
    ).fetchone()
    balance = _balance_as_of(db, fund_id, as_of)
    return balance if lowest is None else min(balance, lowest)


def _append_spend_entry(
    db: sqlite3.Connection,
    fund_id: int,
    as_of: date,
    cents: int,
    *,
    expense_id: int | None = None,
    income_id: int | None = None,
) -> None:
    """Writes a 'spend' entry moving the fund by cents on as_of. Entries
    snapshot absolute balances resolved newest-first, so an entry dated
    behind a later one — a backdated receipt, or a correction dated today
    behind a future-dated top-up — would sit mid-chain and drop out of the
    displayed balance (issue #172). It snapshots the balance as of its
    own date instead, and every later snapshot shifts by the same amount
    in the same transaction, so each keeps its own delta in the fund log.
    Same-day entries resolve by insertion order, so this one is already
    last on its date."""
    db.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source,"
        " expense_id, income_id) VALUES (?, ?, ?, ?, 'spend', ?, ?)",
        (
            fund_id,
            as_of.isoformat(),
            _balance_as_of(db, fund_id, as_of) + cents,
            cents,
            expense_id,
            income_id,
        ),
    )
    db.execute(
        "UPDATE fund_entry SET balance = balance + ? WHERE fund_id = ? AND as_of_date > ?",
        (cents, fund_id, as_of.isoformat()),
    )


def _draw_down_fund(
    db: sqlite3.Connection,
    fund_id: int,
    amount: float,
    txn_date: date,
    detail: str,
    *,
    expense_id: int | None = None,
    income_id: int | None = None,
) -> None:
    """The other half of a fund-funded transaction: a 'spend' fund_entry
    dated the row's txn_date releases the earmark as the row lands.
    detail names the caller in the overdraw 422; the link ids point the
    entry back at the row that drew it, for the fund log."""
    cents = to_cents(amount)
    if cents > _spendable(db, fund_id, txn_date):
        raise HTTPException(status_code=422, detail=detail)
    _append_spend_entry(db, fund_id, txn_date, -cents, expense_id=expense_id, income_id=income_id)


def _reverse_draw_down(
    db: sqlite3.Connection,
    fund_id: int,
    amount: int,
    *,
    expense_id: int | None = None,
    income_id: int | None = None,
) -> None:
    """The compensating half of an expense delete or edit, amount in cents.
    The paired 'spend' entry stays and the correction appends, dated
    today — the day the correction happened, not the row's date.
    'spend'-source entries stay out of the headline, the feed, and the
    budget-year actual, so a correction never moves safe-to-spend — and
    in the report's funds_out it nets against the draw it corrects."""
    _append_spend_entry(
        db, fund_id, date.today(), amount, expense_id=expense_id, income_id=income_id
    )


def _touch_envelope(db: sqlite3.Connection, category_id: int | None, budget_month: str) -> None:
    """Marks an envelope modified in a budget month — the order the
    envelopes card lists them in. Callers pass only discretionary lines:
    a fund-funded one never moved the envelope's bar. seq takes the next
    value of a counter shared by every envelope and month, so two changes
    inside one second, or one request, still rank; an uncategorized line
    belongs to no envelope and writes nothing."""
    if category_id is None:
        return
    db.execute(
        "INSERT INTO category_modification (category_id, budget_month, seq)"
        " VALUES (?, ?, (SELECT COALESCE(MAX(seq), 0) + 1 FROM category_modification))"
        " ON CONFLICT (category_id, budget_month) DO UPDATE SET"
        " seq = excluded.seq, modified_at = excluded.modified_at",
        (category_id, budget_month),
    )


@router.post("/expenses", status_code=201)
def create_expense(expense: ExpenseCreate, db: Db) -> Expense:
    _require(db, "category", expense.category_id, "category")
    _require(db, "fund", expense.fund_id, "fund")
    _require(db, "account", expense.account_id, "account")
    budget_month = expense.budget_month or expense.txn_date.strftime("%Y-%m")
    # The row goes in first so the draw can carry its id. An overdraw 422
    # raises before the commit, and the request's connection closes
    # uncommitted, so the insert never lands.
    cursor = db.execute(
        "INSERT INTO expense_line (txn_date, budget_month, category_id, amount,"
        " is_fixed, funded_from, fund_id, account_id, note, pending)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            expense.txn_date.isoformat(),
            budget_month,
            expense.category_id,
            to_cents(expense.amount),
            expense.is_fixed,
            expense.funded_from,
            expense.fund_id,
            expense.account_id,
            expense.note,
            expense.pending,
        ),
    )
    if expense.funded_from == "fund" and expense.fund_id is not None:
        _draw_down_fund(
            db,
            expense.fund_id,
            expense.amount,
            expense.txn_date,
            "expense exceeds fund balance",
            expense_id=cursor.lastrowid,
        )
    if expense.funded_from == "discretionary":
        _touch_envelope(db, expense.category_id, budget_month)
    db.commit()
    row = db.execute(
        "SELECT id, txn_date, budget_month, category_id, amount, is_fixed,"
        " funded_from, fund_id, account_id, note, pending, created_at"
        " FROM expense_line WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return Expense(**(dict(row) | {"amount": to_dollars(row["amount"])}))


@router.put("/expenses/{expense_id}")
def update_expense(expense_id: int, expense: ExpenseCreate, db: Db) -> Expense:
    """Revises the row in place — a full replace under the create body's
    validation, budget_month defaulting from the txn month, so an item can
    be reassigned to the right month (the prepay pattern). Fund funding is
    corrected with compensating entries (see _reverse_draw_down): a
    same-fund amount change appends one delta entry, a changed funding
    source reverses the old draw-down and freshly draws the new. The
    overdraw guard re-applies either way, checked before anything is
    written, so a 422 changes nothing."""
    old = db.execute(
        "SELECT funded_from, fund_id, amount, category_id, budget_month"
        " FROM expense_line WHERE id = ?",
        (expense_id,),
    ).fetchone()
    if old is None:
        raise HTTPException(status_code=404, detail="expense not found")
    _require(db, "category", expense.category_id, "category")
    _require(db, "fund", expense.fund_id, "fund")
    _require(db, "account", expense.account_id, "account")
    old_fund = old["fund_id"] if old["funded_from"] == "fund" else None
    new_fund = expense.fund_id if expense.funded_from == "fund" else None
    amount = to_cents(expense.amount)
    budget_month = expense.budget_month or expense.txn_date.strftime("%Y-%m")
    if old_fund is not None and old_fund == new_fund:
        delta = amount - old["amount"]
        if delta > _spendable(db, old_fund, date.today()):
            raise HTTPException(status_code=422, detail="expense exceeds fund balance")
        if delta != 0:
            _reverse_draw_down(db, old_fund, -delta, expense_id=expense_id)
    else:
        if new_fund is not None and amount > _spendable(db, new_fund, date.today()):
            raise HTTPException(status_code=422, detail="expense exceeds fund balance")
        if old_fund is not None:
            _reverse_draw_down(db, old_fund, old["amount"], expense_id=expense_id)
        if new_fund is not None:
            _reverse_draw_down(db, new_fund, -amount, expense_id=expense_id)
    db.execute(
        "UPDATE expense_line SET txn_date = ?, budget_month = ?, category_id = ?, amount = ?,"
        " is_fixed = ?, funded_from = ?, fund_id = ?, account_id = ?, note = ?, pending = ?"
        " WHERE id = ?",
        (
            expense.txn_date.isoformat(),
            budget_month,
            expense.category_id,
            amount,
            expense.is_fixed,
            expense.funded_from,
            expense.fund_id,
            expense.account_id,
            expense.note,
            expense.pending,
            expense_id,
        ),
    )
    # Any saved edit modifies the envelope it sits in. A line that moved —
    # to another envelope, another month, or onto a fund — changed the bar
    # it left too; that one is marked first, so the destination, where the
    # change landed, ranks above it.
    left = (
        (old["category_id"], old["budget_month"]) if old["funded_from"] == "discretionary" else None
    )
    joined = (expense.category_id, budget_month) if expense.funded_from == "discretionary" else None
    if left is not None and left != joined:
        _touch_envelope(db, *left)
    if joined is not None:
        _touch_envelope(db, *joined)
    db.commit()
    row = db.execute(
        "SELECT id, txn_date, budget_month, category_id, amount, is_fixed,"
        " funded_from, fund_id, account_id, note, pending, created_at"
        " FROM expense_line WHERE id = ?",
        (expense_id,),
    ).fetchone()
    return Expense(**(dict(row) | {"amount": to_dollars(row["amount"])}))


@router.delete("/expenses/{expense_id}", status_code=204)
def delete_expense(expense_id: int, db: Db) -> None:
    """Hard delete: nothing references an expense row, so a provisional or
    mistaken entry can simply go. A fund-funded row gets its draw-down
    fully reversed in the same transaction — see _reverse_draw_down."""
    row = db.execute(
        "SELECT funded_from, fund_id, amount, category_id, budget_month"
        " FROM expense_line WHERE id = ?",
        (expense_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="expense not found")
    if row["funded_from"] == "fund" and row["fund_id"] is not None:
        _reverse_draw_down(db, row["fund_id"], row["amount"], expense_id=expense_id)
    # The row is about to stop existing, so the mark is the only trace
    # that this envelope's bar just changed.
    if row["funded_from"] == "discretionary":
        _touch_envelope(db, row["category_id"], row["budget_month"])
    db.execute("DELETE FROM expense_line WHERE id = ?", (expense_id,))
    db.commit()


@router.post("/income", status_code=201)
def create_income(income: IncomeCreate, db: Db) -> Income:
    _require(db, "account", income.account_id, "account")
    _require(db, "fund", income.drawn_from_fund_id, "fund")
    # Row first, then the draw carrying its id — see create_expense.
    cursor = db.execute(
        "INSERT INTO income_event (txn_date, budget_month, source, amount,"
        " tax_treatment, account_id, source_label, note, pending, drawn_from_fund_id)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            income.txn_date.isoformat(),
            income.budget_month or income.txn_date.strftime("%Y-%m"),
            income.source,
            to_cents(income.amount),
            income.tax_treatment,
            income.account_id,
            income.source_label,
            income.note,
            income.pending,
            income.drawn_from_fund_id,
        ),
    )
    if income.drawn_from_fund_id is not None:
        _draw_down_fund(
            db,
            income.drawn_from_fund_id,
            income.amount,
            income.txn_date,
            "income draw exceeds fund balance",
            income_id=cursor.lastrowid,
        )
    db.commit()
    row = db.execute(
        "SELECT id, txn_date, budget_month, source, amount, tax_treatment, account_id,"
        " source_label, note, pending, drawn_from_fund_id, created_at"
        " FROM income_event WHERE id = ?",
        (cursor.lastrowid,),
    ).fetchone()
    return Income(**(dict(row) | {"amount": to_dollars(row["amount"])}))


@router.put("/income/{income_id}")
def update_income(income_id: int, income: IncomeCreate, db: Db) -> Income:
    """Revises the row in place — a full replace under the create body's
    validation, so a blanked title or note really clears. Income rows are
    facts nothing references: fixing an entry mistake is a correction, not
    new history, so the append-only rule stays with the balance tables.
    A drawn row's paired 'spend' entry is corrected with compensating
    entries (see _reverse_draw_down): a same-fund amount change appends
    one delta entry, a changed draw reverses the old and freshly draws
    the new — an omitted drawn_from_fund_id really clears the draw. The
    overdraw guard re-applies either way, checked before anything is
    written, so a 422 changes nothing."""
    old = db.execute(
        "SELECT drawn_from_fund_id, amount FROM income_event WHERE id = ?", (income_id,)
    ).fetchone()
    if old is None:
        raise HTTPException(status_code=404, detail="income not found")
    _require(db, "account", income.account_id, "account")
    _require(db, "fund", income.drawn_from_fund_id, "fund")
    old_fund = old["drawn_from_fund_id"]
    new_fund = income.drawn_from_fund_id
    amount = to_cents(income.amount)
    if old_fund is not None and old_fund == new_fund:
        delta = amount - old["amount"]
        if delta > _spendable(db, old_fund, date.today()):
            raise HTTPException(status_code=422, detail="income draw exceeds fund balance")
        if delta != 0:
            _reverse_draw_down(db, old_fund, -delta, income_id=income_id)
    else:
        if new_fund is not None and amount > _spendable(db, new_fund, date.today()):
            raise HTTPException(status_code=422, detail="income draw exceeds fund balance")
        if old_fund is not None:
            _reverse_draw_down(db, old_fund, old["amount"], income_id=income_id)
        if new_fund is not None:
            _reverse_draw_down(db, new_fund, -amount, income_id=income_id)
    db.execute(
        "UPDATE income_event SET txn_date = ?, budget_month = ?, source = ?, amount = ?,"
        " tax_treatment = ?, account_id = ?, source_label = ?, note = ?, pending = ?,"
        " drawn_from_fund_id = ? WHERE id = ?",
        (
            income.txn_date.isoformat(),
            income.budget_month or income.txn_date.strftime("%Y-%m"),
            income.source,
            amount,
            income.tax_treatment,
            income.account_id,
            income.source_label,
            income.note,
            income.pending,
            income.drawn_from_fund_id,
            income_id,
        ),
    )
    db.commit()
    row = db.execute(
        "SELECT id, txn_date, budget_month, source, amount, tax_treatment, account_id,"
        " source_label, note, pending, drawn_from_fund_id, created_at"
        " FROM income_event WHERE id = ?",
        (income_id,),
    ).fetchone()
    return Income(**(dict(row) | {"amount": to_dollars(row["amount"])}))


@router.delete("/income/{income_id}", status_code=204)
def delete_income(income_id: int, db: Db) -> None:
    """Hard delete: nothing references an income row, so removing a
    provisional or mistaken entry leaves nothing dangling. A drawn row
    gets its draw fully reversed in the same transaction — see
    _reverse_draw_down."""
    row = db.execute(
        "SELECT drawn_from_fund_id, amount FROM income_event WHERE id = ?", (income_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="income not found")
    if row["drawn_from_fund_id"] is not None:
        _reverse_draw_down(db, row["drawn_from_fund_id"], row["amount"], income_id=income_id)
    db.execute("DELETE FROM income_event WHERE id = ?", (income_id,))
    db.commit()


@router.get("/budget-month")
def budget_month(db: Db, month: Month = None) -> BudgetMonth:
    target = month or _current_month()
    # The headline must see this month's automatic funding even when the
    # funds list was never read, so the lazy catch-up runs here too.
    apply_monthly_plans(db, date.today())
    totals = db.execute(
        "SELECT funded_in, total_spent FROM v_budget_month WHERE month = ?", (target,)
    ).fetchone()
    if totals:
        baseline, total_spent = totals["funded_in"], totals["total_spent"]
    else:
        # No expense rows yet, so no v_budget_month row — but the month may
        # already be funded ahead (prepay); the baseline is still stored income.
        baseline = db.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM income_event WHERE budget_month = ?",
            (target,),
        ).fetchone()[0]
        total_spent = 0

    fund_contributions = db.execute(
        "SELECT COALESCE(SUM(contribution), 0) FROM fund_entry"
        " WHERE source IN ('monthly_plan', 'top_up') AND substr(as_of_date, 1, 7) = ?",
        (target,),
    ).fetchone()[0]

    rollover_assigned = db.execute(
        "SELECT COALESCE(SUM(contribution), 0) FROM fund_entry"
        " WHERE source = 'rollover' AND substr(as_of_date, 1, 7) = ?",
        (target,),
    ).fetchone()[0]

    envelope_rows = db.execute(
        "SELECT c.id, c.name, c.emoji,"
        " COALESCE((SELECT p.planned FROM category_plan p"
        "           WHERE p.category_id = c.id AND p.effective_month <= ?"
        "           ORDER BY p.effective_month DESC, p.id DESC LIMIT 1), 0) AS planned,"
        " COALESCE((SELECT SUM(e.amount) FROM expense_line e"
        "           WHERE e.category_id = c.id AND e.budget_month = ?"
        "           AND e.funded_from = 'discretionary'), 0) AS spent,"
        " (SELECT m.seq FROM category_modification m"
        "  WHERE m.category_id = c.id AND m.budget_month = ?) AS modified_seq"
        " FROM category c WHERE c.active = 1 ORDER BY c.sort_order, c.id",
        (target, target, target),
    ).fetchall()
    envelopes = [
        Envelope(
            **(
                dict(row)
                | {"planned": to_dollars(row["planned"]), "spent": to_dollars(row["spent"])}
            ),
            remaining=to_dollars(row["planned"] - row["spent"]),
        )
        for row in envelope_rows
    ]
    # Each envelope counts at the larger of its plan or its spend: one
    # with room left reserves the rest of its plan, and an overspent one
    # reserves nothing — its overspend is already in total_spent, and it
    # must not offset another envelope's unspent room.
    envelopes_reserved = sum(max(row["planned"] - row["spent"], 0) for row in envelope_rows)

    # A fund-funded expense posts no category — the fund itself says what
    # the spend was for — so its name rides where the category's would
    # have been; rows carrying both keep the category name.
    expenses = db.execute(
        "SELECT e.id, e.txn_date, e.amount, COALESCE(c.name, f.name) AS category,"
        " e.note, e.created_at, e.category_id, e.funded_from, e.fund_id,"
        " e.account_id, e.is_fixed, e.budget_month, e.pending"
        " FROM expense_line e LEFT JOIN category c ON c.id = e.category_id"
        " LEFT JOIN fund f ON f.id = e.fund_id"
        " WHERE e.budget_month = ?",
        (target,),
    )
    incomes = db.execute(
        "SELECT id, txn_date, amount, source, source_label, note, created_at,"
        " budget_month, tax_treatment, account_id, pending, drawn_from_fund_id AS fund_id"
        " FROM income_event WHERE budget_month = ?",
        (target,),
    )
    # The feed lists exactly the sources the fund_contributions headline
    # subtracts, so it reconciles with the number above it: a 'spend' row
    # would double-count its expense line, and hand-entered (NULL-source)
    # rows are balance restatements that never touched safe-to-spend.
    # fund_entry has no budget_month, so it scopes by calendar month like
    # the headline does.
    fund_entries = db.execute(
        "SELECT e.id, e.as_of_date AS txn_date, e.contribution AS amount,"
        " f.name AS category, e.source, e.created_at"
        " FROM fund_entry e JOIN fund f ON f.id = e.fund_id"
        " WHERE e.source IN ('monthly_plan', 'top_up') AND substr(e.as_of_date, 1, 7) = ?",
        (target,),
    )
    # fund_id stays out of the shared nulls: income rows carry their drawn
    # fund there, selected in the query above.
    no_expense_fields = {
        "category_id": None,
        "funded_from": None,
        "is_fixed": None,
    }
    no_income_fields = {"tax_treatment": None}
    # Each row's stored-cents amount converts as it joins the feed.
    merged = sorted(
        [
            dict(row)
            | {"type": "expense", "source": None, "source_label": None}
            | no_income_fields
            | {"amount": to_dollars(row["amount"])}
            for row in expenses
        ]
        + [
            dict(row)
            | {"type": "income", "category": None}
            | no_expense_fields
            | {"amount": to_dollars(row["amount"])}
            for row in incomes
        ]
        + [
            dict(row)
            | {"type": "fund", "source_label": None, "note": None}
            | no_expense_fields
            | no_income_fields
            | {"fund_id": None, "account_id": None, "budget_month": None, "pending": None}
            | {"amount": to_dollars(row["amount"])}
            for row in fund_entries
        ],
        key=lambda row: (row["txn_date"], row["created_at"], row["id"]),
        reverse=True,
    )

    # Stored cents all the way down: the headline subtraction happens in
    # integers, and dollars appear only at the response boundary.
    safe_to_spend = baseline - fund_contributions - total_spent
    return BudgetMonth(
        month=target,
        baseline=to_dollars(baseline),
        fund_contributions=to_dollars(fund_contributions),
        rollover_assigned=to_dollars(rollover_assigned),
        total_spent=to_dollars(total_spent),
        safe_to_spend=to_dollars(safe_to_spend),
        envelopes_reserved=to_dollars(envelopes_reserved),
        free_after_envelopes=to_dollars(safe_to_spend - envelopes_reserved),
        categories=envelopes,
        activity=[ActivityItem.model_validate(row) for row in merged],
    )


@router.get("/budget-year")
def budget_year(db: Db, year: int | None = None) -> BudgetYear:
    """One row per month: planned (annual_target / 12 from the spend plan
    effective for that month — the latest effective_date on or before the
    month's end, so a mid-year revision splits the year) vs actual — the
    month's lifestyle spend: only the funded_from='discretionary' expense
    lines. A fund-funded one-off's lifestyle cost was incurred as the
    fund was saved, so its delivery-month draw stays out of actual, the
    variance (positive = under plan), and the within-year running total —
    parked money materializing, not this month's cost of living. actual
    splits by the line's category flag into mandatory (the spend that
    can't be cut) and discretionary — everything else, uncategorized
    lines included, since a line only lands on the mandatory side by
    saying so.

    The variance is planned − (actual + fund_plan). planned is the
    whole monthly plan, and that plan budgets for the monthly fund
    contributions, so comparing it against envelope spending alone
    would read every month under plan by the amount being saved.
    fund_plan is the calendar month's 'monthly_plan' entries and
    nothing else: a top-up or a rollover is a windfall or leftover
    being saved, and saving is never spending — counting it would read
    a saved bonus as a blown month, and would count the money twice
    once the fund is drawn as income and spent through the envelopes.

    fund_spent is the other half of what left the household: the
    month's funded_from='fund' expense lines, by budget month like
    actual. actual + fund_spent is total spending, the rate guardrail's
    composition, and it is informational — never part of the variance.
    It reads expense lines rather than funds_out on purpose: funds_out
    also nets the draws that became income rows, and that money is
    counted when it is spent through the envelopes.

    Fund
    activity rides apart as the month's funds flow: funds_in sums the
    calendar month's monthly_plan/top_up/rollover contributions (a
    release reads negative), funds_out nets its 'spend'-source entries —
    netting makes compensating correction entries cancel, so an edit or
    delete never distorts the flow — and NULL-source restatements touch
    neither. One response feeds the plan-vs-actual table and the funds
    table below it. Safe-to-spend keeps its money-leaving-the-pool
    definition; the report reads lifestyle.

    Months outside data-start → the current month are entirely null — the
    app cannot distinguish "no data" from "spent nothing", so a partial
    year must be visibly partial. The current month rides along flagged
    provisional, since it undercounts until it closes."""
    target_year = year if year is not None else date.today().year
    # Like the budget month, the report must see this month's automatic
    # funding even when the funds list was never read.
    apply_monthly_plans(db, date.today())
    current = _current_month()
    data_start = db.execute("SELECT MIN(budget_month) FROM expense_line").fetchone()[0]

    # Split at the line's category: COALESCE sends uncategorized lines to
    # the discretionary side. Fund-funded lines never enter — the filter
    # keeps the table to lifestyle spend.
    spent = {
        row["month"]: (row["mandatory"], row["discretionary"])
        for row in db.execute(
            "SELECT e.budget_month AS month,"
            " SUM(CASE WHEN COALESCE(c.is_mandatory, 0) = 1 THEN e.amount ELSE 0 END)"
            " AS mandatory,"
            " SUM(CASE WHEN COALESCE(c.is_mandatory, 0) = 0 THEN e.amount ELSE 0 END)"
            " AS discretionary"
            " FROM expense_line e LEFT JOIN category c ON c.id = e.category_id"
            " WHERE e.budget_month LIKE ? AND e.funded_from = 'discretionary'"
            " GROUP BY e.budget_month",
            (f"{target_year:04d}-%",),
        )
    }
    fund_spent = {
        row["month"]: row["total"]
        for row in db.execute(
            "SELECT budget_month AS month, SUM(amount) AS total FROM expense_line"
            " WHERE budget_month LIKE ? AND funded_from = 'fund' GROUP BY budget_month",
            (f"{target_year:04d}-%",),
        )
    }
    # Both flows scope by calendar month — fund_entry has no budget_month.
    funds_in = {
        row["month"]: row["total"]
        for row in db.execute(
            "SELECT substr(as_of_date, 1, 7) AS month, SUM(contribution) AS total"
            " FROM fund_entry WHERE source IN ('monthly_plan', 'top_up', 'rollover')"
            " AND substr(as_of_date, 1, 4) = ? GROUP BY month",
            (f"{target_year:04d}",),
        )
    }
    # The budgeted share of funds_in, and the only fund flow the
    # variance counts.
    fund_plan = {
        row["month"]: row["total"]
        for row in db.execute(
            "SELECT substr(as_of_date, 1, 7) AS month, SUM(contribution) AS total"
            " FROM fund_entry WHERE source = 'monthly_plan'"
            " AND substr(as_of_date, 1, 4) = ? GROUP BY month",
            (f"{target_year:04d}",),
        )
    }
    funds_out = {
        row["month"]: row["total"]
        for row in db.execute(
            "SELECT substr(as_of_date, 1, 7) AS month, SUM(contribution) AS total"
            " FROM fund_entry WHERE source = 'spend'"
            " AND substr(as_of_date, 1, 4) = ? GROUP BY month",
            (f"{target_year:04d}",),
        )
    }
    plans = db.execute(
        "SELECT substr(effective_date, 1, 7) AS effective_month, annual_target"
        " FROM spend_plan ORDER BY effective_date, id"
    ).fetchall()

    months: list[BudgetYearMonth] = []
    cumulative = 0.0
    for number in range(1, 13):
        month = f"{target_year:04d}-{number:02d}"
        if data_start is None or not data_start <= month <= current:
            months.append(
                BudgetYearMonth(
                    month=month,
                    planned=None,
                    mandatory=None,
                    discretionary=None,
                    actual=None,
                    fund_plan=None,
                    fund_spent=None,
                    variance=None,
                    cumulative_variance=None,
                    funds_in=None,
                    funds_out=None,
                    provisional=False,
                )
            )
            continue
        planned = next(
            (
                row["annual_target"] / 12
                for row in reversed(plans)
                if row["effective_month"] <= month
            ),
            None,
        )
        mandatory, discretionary = spent.get(month, (0, 0))
        actual = to_dollars(mandatory + discretionary)
        planned_saving = to_dollars(fund_plan.get(month, 0))
        variance = planned - actual - planned_saving if planned is not None else None
        if variance is not None:
            cumulative += variance
        months.append(
            BudgetYearMonth(
                month=month,
                planned=planned,
                mandatory=to_dollars(mandatory),
                discretionary=to_dollars(discretionary),
                actual=actual,
                fund_plan=planned_saving,
                fund_spent=to_dollars(fund_spent.get(month, 0)),
                variance=variance,
                cumulative_variance=cumulative if variance is not None else None,
                funds_in=to_dollars(funds_in.get(month, 0)),
                funds_out=to_dollars(funds_out.get(month, 0)),
                provisional=month == current,
            )
        )
    return BudgetYear(year=target_year, data_start=data_start, months=months)
