"""GET /api/guardrails: the Guyton-Klinger engine fed by live balances
and the effective spend plan. The rate is computed against the latest
month's investable total (every is_investable account), the spend being
tested defaults to the plan's annual target, and ?spend= tries a what-if
level. Null until a spend plan with an initial rate and at least one
balance month exist.
"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from sereno.api.sourcing import age_offsets, current_age
from sereno.db.connection import connect
from sereno.main import app
from sereno.money import to_cents

TODAY = date.today()
LAST_YEAR = (TODAY - timedelta(days=365)).isoformat()


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("SERENO_DB_PATH", str(tmp_path / "sereno.db"))
    with TestClient(app) as client:
        yield client


def execute(sql, params):
    conn = connect()
    try:
        cursor = conn.execute(sql, params)
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def insert_spend_plan(
    annual_target=45000,
    initial_rate=0.0294,
    guardrail_band=0.20,
    drawdown_start=None,
    anchor_mode="stamp_at_drawdown",
    floor_annual=None,
    bridge_raise_coverage=1.5,
    bridge_cut_coverage=1.0,
):
    return execute(
        "INSERT INTO spend_plan (effective_date, annual_target, initial_rate,"
        " guardrail_band, drawdown_start, anchor_mode, floor_annual,"
        " bridge_raise_coverage, bridge_cut_coverage)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            TODAY.isoformat(),
            annual_target,
            initial_rate,
            guardrail_band,
            drawdown_start,
            anchor_mode,
            floor_annual,
            bridge_raise_coverage,
            bridge_cut_coverage,
        ),
    )


def fetch_plans():
    conn = connect()
    try:
        return conn.execute(
            "SELECT effective_date, annual_target, initial_rate, guardrail_band,"
            " drawdown_start, initial_rate_stamped, anchor_mode, floor_annual,"
            " bridge_raise_coverage, bridge_cut_coverage FROM spend_plan ORDER BY id"
        ).fetchall()
    finally:
        conn.close()


def insert_account(
    name,
    kind,
    *,
    is_investable=0,
    withdrawal_priority=None,
    access_age=None,
    owner=None,
    is_liability=0,
    active=1,
):
    return execute(
        "INSERT INTO account (name, kind, tax_treatment, owner, is_liability, is_investable,"
        " withdrawal_priority, access_age, active)"
        " VALUES (?, ?, 'NONE', ?, ?, ?, ?, ?, ?)",
        (name, kind, owner, is_liability, is_investable, withdrawal_priority, access_age, active),
    )


def insert_balance(account_id, balance_usd, as_of_date=None):
    # Dollars in, cents stored — the boundary the API keeps.
    return execute(
        "INSERT INTO balance_entry (account_id, as_of_date, balance_usd) VALUES (?, ?, ?)",
        (account_id, as_of_date or TODAY.isoformat(), to_cents(balance_usd)),
    )


def seed_portfolio():
    """1,500,000 investable across two buckets, plus cash that must not count."""
    insert_balance(insert_account("Brokerage", "fund", is_investable=1), 1_000_000)
    insert_balance(insert_account("Retirement", "retirement", is_investable=1), 500_000)
    insert_balance(insert_account("Chase checking", "cash"), 25_000)


def month_str(months_back):
    """'YYYY-MM' for the month months_back before the current one."""
    total = TODAY.year * 12 + TODAY.month - 1 - months_back
    return f"{total // 12:04d}-{total % 12 + 1:02d}"


def insert_expense(amount, budget_month, funded_from="discretionary", fund_id=None):
    return execute(
        "INSERT INTO expense_line (txn_date, budget_month, amount, funded_from, fund_id)"
        " VALUES (?, ?, ?, ?, ?)",
        (f"{budget_month}-15", budget_month, to_cents(amount), funded_from, fund_id),
    )


def insert_fund(name="Travel fund"):
    return execute("INSERT INTO fund (name, kind) VALUES (?, 'sinking')", (name,))


def insert_fund_contribution(fund_id, amount, as_of_date):
    return execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
        " VALUES (?, ?, ?, ?, 'monthly_plan')",
        (fund_id, as_of_date, to_cents(amount), to_cents(amount)),
    )


class TestPrerequisites:
    def test_returns_null_without_a_spend_plan(self, client):
        seed_portfolio()
        response = client.get("/api/guardrails")
        assert response.status_code == 200
        assert response.json() is None

    def test_returns_null_without_an_initial_rate(self, client):
        seed_portfolio()
        insert_spend_plan(initial_rate=None)
        response = client.get("/api/guardrails")
        assert response.status_code == 200
        assert response.json() is None

    def test_returns_null_without_any_balances(self, client):
        insert_spend_plan()
        response = client.get("/api/guardrails")
        assert response.status_code == 200
        assert response.json() is None


class TestGuardrails:
    def test_defaults_the_tested_spend_to_the_annual_target(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000, initial_rate=0.0294, guardrail_band=0.20)
        response = client.get("/api/guardrails")
        assert response.status_code == 200
        assert response.json() == {
            "investable": 1_500_000.0,
            "spend": 45000.0,
            "annual_target": 45000.0,
            "rate": 0.03,
            "initial_rate": 0.0294,
            "anchor_mode": "stamp_at_drawdown",
            "entered_rate": 0.0294,
            "stamped_rate": None,
            "band": 0.20,
            "lower": 0.0294 * 0.80,
            "upper": 0.0294 * 1.20,
            "zone": "hold",
            "raise_trigger": 45000 / (0.0294 * 0.80),
            "cut_trigger": 45000 / (0.0294 * 1.20),
            "four_percent_spend": 60000.0,
            "spend_source": "target",
            "spend_months": 0,
            "drawdown_start": None,
            "bridge": None,
            "binding": None,
        }

    def test_spend_query_tests_a_what_if_level(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        body = client.get("/api/guardrails", params={"spend": 60000}).json()
        assert body["spend"] == 60000.0
        assert body["spend_source"] == "what_if"
        assert body["annual_target"] == 45000.0
        assert body["rate"] == 0.04
        assert body["zone"] == "cut"

    def test_a_low_rate_lands_in_the_raise_zone(self, client):
        seed_portfolio()
        insert_spend_plan()
        assert client.get("/api/guardrails", params={"spend": 30000}).json()["zone"] == "raise"

    def test_only_investable_accounts_count(self, client):
        # seed_portfolio's 25,000 checking balance must not move the rate
        seed_portfolio()
        insert_spend_plan()
        assert client.get("/api/guardrails").json()["investable"] == 1_500_000.0

    def test_old_entries_carry_forward_into_the_latest_month(self, client):
        # An investable account entered a year ago and never re-entered
        # still counts at its carried value (v_account_monthly carries the
        # latest entry on or before each month's end).
        seed_portfolio()
        insert_balance(insert_account("Old brokerage", "fund", is_investable=1), 400_000, LAST_YEAR)
        insert_spend_plan()
        assert client.get("/api/guardrails").json()["investable"] == 1_900_000.0

    def test_rejects_a_non_positive_spend(self, client):
        seed_portfolio()
        insert_spend_plan()
        assert client.get("/api/guardrails", params={"spend": 0}).status_code == 422


class TestTrailingSpend:
    """The default numerator is trailing actual spending, not the plan's
    target: money that left the household counts whatever funded it, so
    the measure stays continuous across a buffer-to-portfolio transition.
    Short of twelve complete months the figure is annualized from the
    months that exist, and below three the target stands in — labeled
    by spend_source and spend_months either way, so a short window is
    never dressed up as a year."""

    def test_a_year_of_actuals_replaces_the_target(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 36000.0
        assert body["spend_source"] == "actual"
        assert body["spend_months"] == 12
        assert body["rate"] == 0.024
        assert body["annual_target"] == 45000.0

    def test_fund_outflows_count_and_contributions_do_not(self, client):
        # Outflows are the realisation of the smoothed plan the
        # contributions describe — counting both would double-count.
        seed_portfolio()
        insert_spend_plan()
        fund_id = insert_fund()
        for months_back in range(1, 13):
            insert_expense(2000, month_str(months_back))
            insert_fund_contribution(fund_id, 1500, f"{month_str(months_back)}-01")
        insert_expense(5000, month_str(1), funded_from="fund", fund_id=fund_id)
        assert client.get("/api/guardrails").json()["spend"] == 29000.0

    def test_the_window_is_the_last_twelve_complete_months(self, client):
        # The in-progress month undercounts and stays out; a thirteenth
        # month back has aged out of the window.
        seed_portfolio()
        insert_spend_plan()
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        insert_expense(9999, month_str(0))
        insert_expense(8888, month_str(13))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 36000.0
        assert body["spend_months"] == 12

    def test_a_short_history_falls_back_to_the_target(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        insert_expense(3000, month_str(1))
        insert_expense(3000, month_str(2))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 45000.0
        assert body["spend_source"] == "target"
        assert body["spend_months"] == 2

    def test_a_current_month_only_history_counts_no_complete_months(self, client):
        seed_portfolio()
        insert_spend_plan()
        insert_expense(3000, month_str(0))
        body = client.get("/api/guardrails").json()
        assert body["spend_source"] == "target"
        assert body["spend_months"] == 0


class TestAnnualizedSpend:
    """With three to eleven complete months of history the numerator is
    the spending over those months, annualized — the plan's target is
    the wrong stand-in for a household five months in and spending well
    above it, right when the reading matters most. The composition is
    the trailing window's: envelope spending plus fund-paid spending,
    never contributions. One or two months times twelve is too noisy to
    act on, so the target still stands in below three."""

    def test_a_partial_year_of_actuals_is_annualized(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        for months_back in range(1, 6):
            insert_expense(5000, month_str(months_back))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 60000.0  # 25,000 over 5 months × 12
        assert body["spend_source"] == "annualized"
        assert body["spend_months"] == 5
        assert body["rate"] == 0.04
        assert body["annual_target"] == 45000.0

    def test_three_months_is_enough_to_annualize(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        for months_back in range(1, 4):
            insert_expense(4000, month_str(months_back))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 48000.0
        assert body["spend_source"] == "annualized"
        assert body["spend_months"] == 3

    def test_eleven_months_is_still_annualized(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        for months_back in range(1, 12):
            insert_expense(3300, month_str(months_back))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 39600.0  # 36,300 over 11 months × 12
        assert body["spend_source"] == "annualized"
        assert body["spend_months"] == 11

    def test_fund_paid_spending_counts_and_contributions_do_not(self, client):
        # Four months at 8,000 and one at 26,000 — 18,000 of it a
        # purchase paid from a fund — annualize to 139,200. The 1,500
        # saved into the fund each month is not spending.
        seed_portfolio()
        insert_spend_plan(annual_target=96000)
        fund_id = insert_fund()
        for months_back in range(1, 6):
            insert_expense(8000, month_str(months_back))
            insert_fund_contribution(fund_id, 1500, f"{month_str(months_back)}-01")
        insert_expense(18000, month_str(2), funded_from="fund", fund_id=fund_id)
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 139200.0
        assert body["spend_source"] == "annualized"

    def test_a_month_with_nothing_logged_still_divides(self, client):
        # History runs from the first logged expense: a quiet month
        # inside it is a month of zero spending, not a month to skip.
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        insert_expense(6000, month_str(4))
        insert_expense(6000, month_str(1))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 36000.0  # 12,000 over 4 months × 12
        assert body["spend_months"] == 4

    def test_the_in_progress_month_stays_out(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        for months_back in range(1, 6):
            insert_expense(5000, month_str(months_back))
        insert_expense(9999, month_str(0))
        body = client.get("/api/guardrails").json()
        assert body["spend"] == 60000.0
        assert body["spend_months"] == 5

    def test_a_what_if_spend_still_wins(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000)
        for months_back in range(1, 6):
            insert_expense(5000, month_str(months_back))
        body = client.get("/api/guardrails", params={"spend": 30000}).json()
        assert body["spend"] == 30000.0
        assert body["spend_source"] == "what_if"
        assert body["spend_months"] == 5


FIRST_OF_MONTH = TODAY.replace(day=1).isoformat()


class TestInitialRateStamp:
    """Once drawdown_start arrives, the first guardrails read appends a
    stamped spend_plan row whose initial_rate is the actual rate as of
    that date — the anchor captured from reality at the moment it starts
    functioning as one, replacing the hand-set constant. Set once: the
    stamp never repeats and a later hand revision stands."""

    def test_the_first_read_after_drawdown_begins_stamps_the_anchor(self, client):
        seed_portfolio()
        insert_spend_plan(initial_rate=0.05, drawdown_start=FIRST_OF_MONTH)
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        body = client.get("/api/guardrails").json()
        stamped_rate = 36000 / 1_500_000
        assert body["initial_rate"] == stamped_rate
        assert body["lower"] == stamped_rate * 0.80
        assert body["upper"] == stamped_rate * 1.20
        original, stamp = fetch_plans()
        assert original["initial_rate_stamped"] == 0
        # The stamp lands effective the day it is observed — the rate is
        # as of drawdown_start, but backdating the row would leave it
        # shadowed by the plan row that scheduled the drawdown.
        assert stamp["effective_date"] == TODAY.isoformat()
        assert stamp["initial_rate"] == stamped_rate
        assert stamp["initial_rate_stamped"] == 1
        assert stamp["annual_target"] == 45000
        assert stamp["guardrail_band"] == 0.20
        assert stamp["drawdown_start"] == FIRST_OF_MONTH

    def test_the_stamp_lands_once(self, client):
        seed_portfolio()
        insert_spend_plan(drawdown_start=FIRST_OF_MONTH)
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        client.get("/api/guardrails")
        client.get("/api/guardrails")
        assert len(fetch_plans()) == 2

    def test_a_future_drawdown_start_stamps_nothing(self, client):
        seed_portfolio()
        future = f"{month_str(-2)}-01"
        insert_spend_plan(drawdown_start=future)
        body = client.get("/api/guardrails").json()
        assert body["initial_rate"] == 0.0294
        assert body["drawdown_start"] == future
        assert len(fetch_plans()) == 1

    def test_a_later_hand_revision_never_restamps(self, client):
        seed_portfolio()
        insert_spend_plan(drawdown_start=FIRST_OF_MONTH)
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        client.get("/api/guardrails")
        insert_spend_plan(initial_rate=0.05, drawdown_start=FIRST_OF_MONTH)
        body = client.get("/api/guardrails").json()
        assert body["initial_rate"] == 0.05
        assert len(fetch_plans()) == 3

    def test_a_short_history_stamps_from_the_target(self, client):
        seed_portfolio()
        insert_spend_plan(annual_target=45000, initial_rate=0.05, drawdown_start=FIRST_OF_MONTH)
        insert_expense(3000, month_str(1))
        body = client.get("/api/guardrails").json()
        assert body["initial_rate"] == 45000 / 1_500_000

    def test_a_partial_year_stamps_from_the_annualized_spend(self, client):
        # The stamp resolves its numerator the way the reading does, so
        # an anchor captured five months in is not built on the target.
        seed_portfolio()
        insert_spend_plan(annual_target=45000, initial_rate=0.05, drawdown_start=FIRST_OF_MONTH)
        for months_back in range(1, 6):
            insert_expense(5000, month_str(months_back))
        body = client.get("/api/guardrails").json()
        assert body["initial_rate"] == 60000 / 1_500_000
        assert body["stamped_rate"] == 60000 / 1_500_000

    def test_the_stamp_reads_actuals_as_of_the_drawdown_date(self, client):
        # Drawdown began last month; the stamp reads the window and the
        # portfolio as of that date, so the anchor comes out the same
        # however late the server first looks. Last month's 9,000 spend
        # and today's higher balance stay out of the stamped rate.
        account = insert_account("Brokerage", "fund", is_investable=1)
        insert_balance(account, 1_000_000, f"{month_str(2)}-15")
        insert_balance(account, 1_500_000)
        insert_spend_plan(initial_rate=0.05, drawdown_start=f"{month_str(1)}-01")
        for months_back in range(2, 14):
            insert_expense(3000, month_str(months_back))
        insert_expense(9000, month_str(1))
        body = client.get("/api/guardrails").json()
        assert body["initial_rate"] == 36000 / 1_000_000

    def test_the_stamp_carries_the_bridge_settings_forward(self, client):
        # The stamp is a whole new plan row. Anything it did not copy
        # would silently fall back to its default the day drawdown
        # begins — the floor gone, the thresholds reset.
        seed_portfolio()
        insert_spend_plan(
            drawdown_start=FIRST_OF_MONTH,
            floor_annual=30000,
            bridge_raise_coverage=1.4,
            bridge_cut_coverage=0.9,
        )
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        client.get("/api/guardrails")
        _, stamp = fetch_plans()
        assert stamp["initial_rate_stamped"] == 1
        assert stamp["floor_annual"] == 30000
        assert stamp["bridge_raise_coverage"] == 1.4
        assert stamp["bridge_cut_coverage"] == 0.9
        assert stamp["anchor_mode"] == "stamp_at_drawdown"

    def test_a_fixed_anchor_never_stamps(self, client):
        # anchor_mode fixed keeps the entered rate for good: drawdown has
        # begun and a year of actuals says 2.40%, but the band stays
        # centred on the 5% that was typed, and no row is appended.
        seed_portfolio()
        insert_spend_plan(initial_rate=0.05, drawdown_start=FIRST_OF_MONTH, anchor_mode="fixed")
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        body = client.get("/api/guardrails").json()
        assert body["initial_rate"] == 0.05
        assert body["lower"] == 0.05 * 0.80
        assert body["upper"] == 0.05 * 1.20
        assert len(fetch_plans()) == 1

    def test_the_stamp_waits_for_balances_as_of_drawdown(self, client):
        # Every balance postdates the drawdown month, so there is no
        # portfolio to anchor against yet: the hand-set rate stands and
        # nothing is appended.
        seed_portfolio()
        insert_spend_plan(drawdown_start=f"{month_str(1)}-01")
        body = client.get("/api/guardrails").json()
        assert body["initial_rate"] == 0.0294
        assert len(fetch_plans()) == 1


class TestAnchorRates:
    """The response names the anchor's mode and both rates behind it —
    the one that was entered and the one a stamp put in force — so a
    stamp that loosened the band is visible instead of silent."""

    def test_an_unstamped_plan_reports_its_entered_rate(self, client):
        seed_portfolio()
        insert_spend_plan(initial_rate=0.05)
        body = client.get("/api/guardrails").json()
        assert body["anchor_mode"] == "stamp_at_drawdown"
        assert body["entered_rate"] == 0.05
        assert body["stamped_rate"] is None
        assert body["initial_rate"] == 0.05

    def test_a_stamp_reports_both_rates(self, client):
        # The stamp moved the anchor from the typed 5% to the actual
        # 2.40%: initial_rate is the rate in force, and the pair beside
        # it says where it came from.
        seed_portfolio()
        insert_spend_plan(initial_rate=0.05, drawdown_start=FIRST_OF_MONTH)
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        body = client.get("/api/guardrails").json()
        assert body["entered_rate"] == 0.05
        assert body["stamped_rate"] == 36000 / 1_500_000
        assert body["initial_rate"] == body["stamped_rate"]

    def test_a_hand_revision_after_the_stamp_is_the_entered_rate(self, client):
        seed_portfolio()
        insert_spend_plan(initial_rate=0.05, drawdown_start=FIRST_OF_MONTH)
        for months_back in range(1, 13):
            insert_expense(3000, month_str(months_back))
        client.get("/api/guardrails")
        insert_spend_plan(initial_rate=0.06, drawdown_start=FIRST_OF_MONTH)
        body = client.get("/api/guardrails").json()
        assert body["entered_rate"] == 0.06
        assert body["stamped_rate"] is None

    def test_a_fixed_plan_reports_its_mode(self, client):
        seed_portfolio()
        insert_spend_plan(initial_rate=0.05, drawdown_start=FIRST_OF_MONTH, anchor_mode="fixed")
        body = client.get("/api/guardrails").json()
        assert body["anchor_mode"] == "fixed"
        assert body["entered_rate"] == 0.05
        assert body["stamped_rate"] is None


# The bridge runs on the planners' age axis, so its fixtures are stated
# relative to the derived age: a gate 9.5 years out opens in the tenth
# year from now, leaving the rest of this year plus nine full years.
AGE = current_age(TODAY)
GATE = AGE + 9.5
UNLOCK_YEAR = TODAY.year + 10
THIS_YEAR_LEFT = (13 - TODAY.month) / 12
BRIDGE_YEARS = THIS_YEAR_LEFT + 9


def seed_bridge_portfolio(gate=GATE, owner="you"):
    """850,000 reachable — two ungated withdrawal tiers and two cash
    accounts — beside a gated 401(k) and everything that is not
    spendable money."""
    insert_balance(insert_account("ETH", "eth", is_investable=1, withdrawal_priority=1), 300_000)
    insert_balance(
        insert_account("Brokerage", "brokerage_fund", is_investable=1, withdrawal_priority=2),
        500_000,
    )
    insert_balance(
        insert_account(
            "401(k)",
            "401k",
            is_investable=1,
            withdrawal_priority=3,
            access_age=gate,
            owner=owner,
        ),
        400_000,
    )
    insert_balance(insert_account("Chase checking", "cash"), 20_000)
    insert_balance(insert_account("Cash Plus", "cash_plus"), 30_000)
    insert_balance(insert_account("Home", "home"), 600_000)
    insert_balance(insert_account("Car", "other"), 15_000)
    insert_balance(insert_account("Mortgage", "mortgage", is_liability=1), 200_000)


def insert_spend_bands(*bands):
    """One saved schedule version effective today: (start, end, amount)
    rows, end None for an open-ended band."""
    version = execute(
        "INSERT INTO spend_band_version (effective_date) VALUES (?)", (TODAY.isoformat(),)
    )
    for start_year, end_year, annual_amount in bands:
        execute(
            "INSERT INTO spend_band (version_id, start_year, end_year, annual_amount)"
            " VALUES (?, ?, ?, ?)",
            (version, start_year, end_year, annual_amount),
        )


def insert_category(name, planned, *, is_mandatory=1, active=1, effective_month="2020-01"):
    category_id = execute(
        "INSERT INTO category (name, is_mandatory, active) VALUES (?, ?, ?)",
        (name, is_mandatory, active),
    )
    insert_category_plan(category_id, planned, effective_month)
    return category_id


def insert_category_plan(category_id, planned, effective_month):
    return execute(
        "INSERT INTO category_plan (category_id, effective_month, planned) VALUES (?, ?, ?)",
        (category_id, effective_month, to_cents(planned)),
    )


def bridge(client, **params):
    return client.get("/api/guardrails", params=params).json()["bridge"]


class TestBridge:
    """The second guardrail: accessible assets against the spending due
    before the first locked account opens. Null when no bucket is gated
    — with nothing locked there is no bridge to cross."""

    def test_null_when_no_account_is_gated(self, client):
        insert_balance(
            insert_account("ETH", "eth", is_investable=1, withdrawal_priority=1), 300_000
        )
        insert_balance(insert_account("Chase checking", "cash"), 20_000)
        insert_spend_plan()
        body = client.get("/api/guardrails").json()
        assert body["investable"] == 300_000
        assert body["bridge"] is None

    def test_accessible_is_the_ungated_tiers_plus_cash(self, client):
        # Cash is left out of investable on purpose — fund cash is an
        # earmarked obligation — but it is bridge money and counts
        # here. The gated 401(k), the home, the car and the mortgage
        # do not.
        seed_bridge_portfolio()
        insert_spend_plan()
        assert bridge(client)["accessible"] == 850_000

    def test_an_inactive_account_is_not_accessible(self, client):
        seed_bridge_portfolio()
        insert_balance(insert_account("Old savings", "cash", active=0), 40_000)
        insert_spend_plan()
        assert bridge(client)["accessible"] == 850_000

    def test_a_gated_cash_account_is_not_accessible(self, client):
        seed_bridge_portfolio()
        insert_balance(insert_account("Locked CD", "cash", access_age=GATE + 5), 40_000)
        insert_spend_plan()
        assert bridge(client)["accessible"] == 850_000

    def test_each_account_counts_its_newest_balance(self, client):
        seed_bridge_portfolio()
        savings = insert_account("Savings", "cash")
        insert_balance(savings, 90_000, f"{month_str(3)}-10")
        insert_balance(savings, 10_000, f"{month_str(1)}-10")
        insert_spend_plan()
        assert bridge(client)["accessible"] == 860_000

    def test_the_unlock_is_read_on_the_forecast_age_axis(self, client):
        # The forecast first draws a 59.5-style gate in the year its
        # owner reaches the next whole age, so that year is the unlock.
        seed_bridge_portfolio()
        insert_spend_plan()
        body = bridge(client)
        assert body["first_unlock_age"] == GATE
        assert body["unlock_year"] == UNLOCK_YEAR
        assert body["years_to_unlock"] == pytest.approx(BRIDGE_YEARS)

    def test_a_spouse_gate_lands_on_the_callers_age_axis(self, client):
        offset = age_offsets(TODAY)["spouse"]
        seed_bridge_portfolio(gate=GATE + offset, owner="spouse")
        insert_spend_plan()
        body = bridge(client)
        assert body["first_unlock_age"] == GATE
        assert body["unlock_year"] == UNLOCK_YEAR

    def test_the_earliest_gate_is_the_unlock(self, client):
        seed_bridge_portfolio()
        insert_balance(
            insert_account(
                "HSA", "hsa", is_investable=1, withdrawal_priority=4, access_age=GATE + 5
            ),
            50_000,
        )
        insert_spend_plan()
        assert bridge(client)["first_unlock_age"] == GATE

    def test_need_is_the_target_for_every_year_before_the_unlock(self, client):
        # Zero real growth: the rest of this year plus nine full years.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        assert bridge(client)["need"] == pytest.approx(70_000 * BRIDGE_YEARS)

    def test_coverage_inside_the_thresholds_holds(self, client):
        # 850,000 against nine-and-a-bit years of 70,000 covers the
        # bridge between 1.21 and 1.34 times, whatever the month.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        body = bridge(client)
        need = 70_000 * BRIDGE_YEARS
        assert body["coverage"] == pytest.approx(850_000 / need)
        assert body["zone"] == "hold"
        assert body["raise_coverage"] == 1.5
        assert body["cut_coverage"] == 1.0
        assert body["raise_trigger"] == pytest.approx(1.5 * need)
        assert body["cut_trigger"] == pytest.approx(need)

    def test_cuts_when_the_plan_is_not_covered(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=100_000)
        assert bridge(client)["zone"] == "cut"

    def test_raises_when_the_bridge_is_covered_with_room(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=45_000)
        assert bridge(client)["zone"] == "raise"

    def test_the_thresholds_come_from_the_plan(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, bridge_raise_coverage=1.2, bridge_cut_coverage=0.9)
        body = bridge(client)
        assert body["zone"] == "raise"
        assert body["raise_coverage"] == 1.2
        assert body["cut_coverage"] == 0.9
        assert body["cut_trigger"] == pytest.approx(0.9 * 70_000 * BRIDGE_YEARS)

    def test_the_triggers_are_labelled_with_the_year_they_hold_for(self, client):
        # The need falls every year as the unlock approaches, so a
        # trigger is this year's level, never a permanent safe one.
        seed_bridge_portfolio()
        insert_spend_plan()
        assert bridge(client)["trigger_year"] == TODAY.year

    def test_null_once_the_first_gate_has_opened(self, client):
        seed_bridge_portfolio(gate=AGE - 0.5)
        insert_spend_plan()
        assert client.get("/api/guardrails").json()["bridge"] is None

    def test_null_in_the_year_the_gate_opens(self, client):
        seed_bridge_portfolio(gate=AGE)
        insert_spend_plan()
        assert client.get("/api/guardrails").json()["bridge"] is None

    def test_the_rate_guardrail_is_unchanged_beside_the_bridge(self, client):
        # Two measures, two denominators: investable still counts the
        # locked 401(k) and still leaves cash out.
        seed_bridge_portfolio()
        insert_spend_plan()
        assert client.get("/api/guardrails").json()["investable"] == 1_200_000


class TestBridgeSpendBands:
    """Each bridge year takes its amount from the saved spend bands,
    falling back to the target — so a cost the schedule dates into the
    future is counted now, not once it has been paid for a year."""

    def test_a_banded_year_takes_the_band_amount(self, client):
        # Three years of 100,000 inside a 70,000 plan: 30,000 more need
        # for each of exactly those years.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_spend_bands((TODAY.year + 2, TODAY.year + 4, 100_000))
        assert bridge(client)["need"] == pytest.approx(70_000 * BRIDGE_YEARS + 3 * 30_000)

    def test_a_band_on_the_current_year_is_prorated_like_the_target(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_spend_bands((TODAY.year, TODAY.year, 82_000))
        assert bridge(client)["need"] == pytest.approx(82_000 * THIS_YEAR_LEFT + 70_000 * 9)

    def test_an_open_ended_band_runs_to_the_unlock_and_no_further(self, client):
        # From the sixth year on: five bridge years, then the unlock
        # year, which is never charged.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_spend_bands((TODAY.year + 5, None, 90_000))
        assert bridge(client)["need"] == pytest.approx(70_000 * BRIDGE_YEARS + 5 * 20_000)

    def test_a_band_after_the_unlock_changes_nothing(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_spend_bands((UNLOCK_YEAR, UNLOCK_YEAR + 10, 150_000))
        assert bridge(client)["need"] == pytest.approx(70_000 * BRIDGE_YEARS)

    def test_the_zone_follows_the_banded_need(self, client):
        # The flat 70,000 plan holds; the same plan with a scheduled
        # step to 110,000 does not cover the bridge.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_spend_bands((TODAY.year + 1, None, 110_000))
        assert bridge(client)["zone"] == "cut"


class TestBridgeFloor:
    """Coverage at a second level: the floor, the spending the household
    cannot go below. Under the floor's own need a cut no longer fixes
    the bridge, so the zone says so instead of saying cut."""

    def test_the_plans_floor_is_the_floor(self, client):
        seed_bridge_portfolio()
        insert_category("Groceries", 500)
        insert_spend_plan(annual_target=70_000, floor_annual=40_000)
        body = bridge(client)
        floor_need = 40_000 * BRIDGE_YEARS
        assert body["floor"] == 40_000
        assert body["floor_source"] == "plan"
        assert body["floor_need"] == pytest.approx(floor_need)
        assert body["floor_coverage"] == pytest.approx(850_000 / floor_need)
        assert body["floor_trigger"] == pytest.approx(floor_need)

    def test_the_mandatory_envelopes_stand_in_for_a_missing_floor(self, client):
        # 500 + 2,000 a month of spend that cannot be cut is 30,000 a
        # year; the discretionary envelope is not part of the floor.
        seed_bridge_portfolio()
        insert_category("Groceries", 500)
        insert_category("Rent", 2_000)
        insert_category("Fun", 800, is_mandatory=0)
        insert_spend_plan(annual_target=70_000)
        body = bridge(client)
        assert body["floor"] == 30_000
        assert body["floor_source"] == "mandatory"
        assert body["floor_need"] == pytest.approx(30_000 * BRIDGE_YEARS)

    def test_the_mandatory_floor_reads_each_envelopes_current_plan(self, client):
        seed_bridge_portfolio()
        groceries = insert_category("Groceries", 500)
        insert_category_plan(groceries, 700, month_str(1))
        insert_category_plan(groceries, 900, month_str(-2))
        insert_category("Old lease", 2_000, active=0)
        insert_spend_plan(annual_target=70_000)
        assert bridge(client)["floor"] == 8_400

    def test_no_floor_leaves_its_fields_null(self, client):
        seed_bridge_portfolio()
        insert_category("Fun", 800, is_mandatory=0)
        insert_spend_plan(annual_target=100_000)
        body = bridge(client)
        assert body["floor"] is None
        assert body["floor_source"] is None
        assert body["floor_need"] is None
        assert body["floor_coverage"] is None
        assert body["floor_trigger"] is None
        assert body["zone"] == "cut"

    def test_floor_short_when_accessible_is_under_the_floor_need(self, client):
        # Nine-and-a-bit years of a 100,000 floor is more than the
        # 850,000 reachable: cutting to the floor still does not cross
        # the bridge.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=120_000, floor_annual=100_000)
        body = bridge(client)
        assert body["floor_coverage"] < 1
        assert body["zone"] == "floor_short"

    def test_a_covered_floor_leaves_the_plan_level_zone(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=100_000, floor_annual=60_000)
        assert bridge(client)["zone"] == "cut"


class TestBridgeWhatIf:
    """?spend= asks the bridge the forecast's question — what if we
    lived at this overall level? — so the whole schedule scales by
    spend over the plan's target. The floor is not a spending choice
    and does not move."""

    def test_a_what_if_spend_replaces_the_target(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        assert bridge(client, spend=90_000)["need"] == pytest.approx(90_000 * BRIDGE_YEARS)

    def test_a_what_if_spend_scales_the_bands_with_it(self, client):
        # Twice the target is twice every year, banded or not.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_spend_bands((TODAY.year + 2, TODAY.year + 4, 100_000))
        planned = 70_000 * BRIDGE_YEARS + 3 * 30_000
        assert bridge(client, spend=140_000)["need"] == pytest.approx(2 * planned)

    def test_a_what_if_spend_moves_the_zone_and_triggers(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        body = bridge(client, spend=100_000)
        assert body["zone"] == "cut"
        assert body["cut_trigger"] == pytest.approx(100_000 * BRIDGE_YEARS)

    def test_a_what_if_spend_leaves_the_floor_alone(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, floor_annual=40_000)
        body = bridge(client, spend=140_000)
        assert body["floor"] == 40_000
        assert body["floor_need"] == pytest.approx(40_000 * BRIDGE_YEARS)


class TestBinding:
    """The response names which guardrail is the stricter, so the
    screens can call it out and the Dashboard can show the worse zone.
    The seeded portfolio is 1,200,000 investable and 850,000 reachable."""

    def test_the_bridge_binds_when_it_is_stricter(self, client):
        # 100,000 a year is 8.33% of investable — inside the band of an
        # 8.33% anchor — but more than the bridge covers.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=100_000, initial_rate=100_000 / 1_200_000)
        body = client.get("/api/guardrails").json()
        assert body["zone"] == "hold"
        assert body["bridge"]["zone"] == "cut"
        assert body["binding"] == "bridge"

    def test_the_rate_binds_when_it_is_stricter(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, initial_rate=0.03)
        body = client.get("/api/guardrails").json()
        assert body["zone"] == "cut"
        assert body["bridge"]["zone"] == "hold"
        assert body["binding"] == "rate"

    def test_a_holding_bridge_binds_over_a_raising_rate(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, initial_rate=0.10)
        body = client.get("/api/guardrails").json()
        assert body["zone"] == "raise"
        assert body["bridge"]["zone"] == "hold"
        assert body["binding"] == "bridge"

    def test_agreeing_guardrails_bind_neither(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, initial_rate=70_000 / 1_200_000)
        body = client.get("/api/guardrails").json()
        assert body["zone"] == body["bridge"]["zone"] == "hold"
        assert body["binding"] is None

    def test_a_what_if_spend_moves_the_binding_guardrail(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, initial_rate=100_000 / 1_200_000)
        body = client.get("/api/guardrails", params={"spend": 100_000}).json()
        assert body["binding"] == "bridge"


def insert_assumption(inflation_pct=3):
    return execute(
        "INSERT INTO assumption (effective_date, return_pct, inflation_pct) VALUES (?, 7, ?)",
        (TODAY.isoformat(), inflation_pct),
    )


def seed_mortgage_terms(payoff_years_out):
    """A made-up loan: $2,000 a month (P&I plus extra) at a zero rate,
    sized to end on a $500 stub in June of the year payoff_years_out
    from now. Its $400 of escrow is not part of the payment."""
    account = insert_account("Loan", "mortgage", is_liability=1)
    months = payoff_years_out * 12 + 6 - TODAY.month
    insert_balance(account, (months - 1) * 2_000 + 500)
    execute(
        "INSERT INTO mortgage (effective_date, account_id, annual_rate, monthly_pi,"
        " monthly_extra, monthly_escrow) VALUES (?, ?, 0, 1500, 500, 400)",
        (TODAY.isoformat(), account),
    )


def eroded(years_out):
    """A year of the $2,000 payment, years_out from now, in today's
    dollars at 3% inflation."""
    return 24_000 / 1.03**years_out


class TestBridgeMortgage:
    """The mortgage's P&I and extra principal are a fixed nominal
    payment, so the bridge charges its share of each year's spending at
    what it really costs that year — eroding with inflation, ended at
    the payoff — and holds only the rest flat. Figures are made up."""

    def test_the_need_counts_the_payment_eroding(self, client):
        # The payoff is past the unlock: this year at the full level,
        # then nine years of $46,000 plus the shrinking payment.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=15)
        need = 70_000 * THIS_YEAR_LEFT + sum(46_000 + eroded(n) for n in range(1, 10))
        assert bridge(client)["need"] == pytest.approx(need)

    def test_a_payoff_before_the_unlock_ends_the_payment(self, client):
        # Paid off in June five years out: four full years of the
        # payment, five payments and the stub, then four years without.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        need = (
            70_000 * THIS_YEAR_LEFT
            + sum(46_000 + eroded(n) for n in range(1, 5))
            + 46_000
            + 10_500 / 1.03**5
            + 4 * 46_000
        )
        assert bridge(client)["need"] == pytest.approx(need)

    def test_the_zone_and_triggers_follow_the_adjusted_need(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        body = bridge(client)
        assert body["coverage"] == pytest.approx(850_000 / body["need"])
        assert body["cut_trigger"] == pytest.approx(body["need"])

    def test_a_band_starting_before_the_payoff_contains_the_payment(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=15)
        insert_spend_bands((TODAY.year + 2, TODAY.year + 3, 100_000))
        need = 70_000 * THIS_YEAR_LEFT + sum(
            (76_000 if n in (2, 3) else 46_000) + eroded(n) for n in range(1, 10)
        )
        assert bridge(client)["need"] == pytest.approx(need)

    def test_a_band_starting_in_the_payoff_year_counts_as_entered(self, client):
        # The band was written with the mortgage gone: its five bridge
        # years cost exactly what it says.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        insert_spend_bands((TODAY.year + 5, None, 60_000))
        need = 70_000 * THIS_YEAR_LEFT + sum(46_000 + eroded(n) for n in range(1, 5)) + 5 * 60_000
        assert bridge(client)["need"] == pytest.approx(need)

    def test_a_what_if_spend_scales_the_rest_not_the_payment(self, client):
        # Twice the target is $116,000 of everything else: the payment
        # is fixed by the loan.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=15)
        need = 140_000 * THIS_YEAR_LEFT + sum(116_000 + eroded(n) for n in range(1, 10))
        assert bridge(client, spend=140_000)["need"] == pytest.approx(need)

    def test_the_bridge_says_the_adjustment_is_applied(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        assert bridge(client)["mortgage_adjustment"] == {
            "monthly_payment": 2_000.0,
            "payoff_date": f"{TODAY.year + 5}-06-01",
            "inflation_pct": 3.0,
        }

    def test_no_mortgage_terms_leave_the_need_as_it_was(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        body = bridge(client)
        assert body["mortgage_adjustment"] is None
        assert body["need"] == pytest.approx(70_000 * BRIDGE_YEARS)

    def test_no_inflation_assumption_leaves_the_need_as_it_was(self, client):
        # Nothing to deflate the payment by, so nothing is adjusted —
        # the bridge never borrows a default rate.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000)
        seed_mortgage_terms(payoff_years_out=5)
        body = bridge(client)
        assert body["mortgage_adjustment"] is None
        assert body["need"] == pytest.approx(70_000 * BRIDGE_YEARS)


class TestBridgeMortgageFloor:
    """The floor is a spend level too, and it contains the payment:
    its need erodes and ends with the mortgage the same way, so the
    floor is never held to a payment that has shrunk or stopped."""

    def floor_need(self, rest):
        # Paid off in June five years out, against a bridge of this
        # year plus nine: four full years of the payment, the payoff
        # year's five payments and stub, then four years without.
        floor = rest + 24_000
        return (
            floor * THIS_YEAR_LEFT
            + sum(rest + eroded(n) for n in range(1, 5))
            + rest
            + 10_500 / 1.03**5
            + 4 * rest
        )

    def test_a_plan_floor_erodes_and_ends_with_the_payment(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, floor_annual=40_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        body = bridge(client)
        floor_need = self.floor_need(rest=16_000)
        assert body["floor"] == 40_000
        assert body["floor_need"] == pytest.approx(floor_need)
        assert body["floor_coverage"] == pytest.approx(850_000 / floor_need)
        assert body["floor_trigger"] == pytest.approx(floor_need)

    def test_a_mandatory_envelope_floor_gets_the_same_split(self, client):
        # 500 + 2,000 a month of mandatory envelopes is a 30,000 floor,
        # 6,000 of it not the payment.
        seed_bridge_portfolio()
        insert_category("Groceries", 500)
        insert_category("Mortgage", 2_000)
        insert_spend_plan(annual_target=70_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        body = bridge(client)
        assert body["floor_source"] == "mandatory"
        assert body["floor_need"] == pytest.approx(self.floor_need(rest=6_000))

    def test_the_adjusted_floor_need_decides_floor_short(self, client):
        # Flat, a 95,000 floor needs more than the 850,000 reachable;
        # with the payment ending five years out it is covered.
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=120_000, floor_annual=95_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        body = bridge(client)
        assert 95_000 * BRIDGE_YEARS > 850_000
        assert body["floor_coverage"] > 1
        assert body["zone"] == "cut"

    def test_a_what_if_spend_still_leaves_the_floor_alone(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, floor_annual=40_000)
        insert_assumption()
        seed_mortgage_terms(payoff_years_out=5)
        body = bridge(client, spend=140_000)
        assert body["floor_need"] == pytest.approx(self.floor_need(rest=16_000))

    def test_no_mortgage_terms_leave_the_floor_need_as_it_was(self, client):
        seed_bridge_portfolio()
        insert_spend_plan(annual_target=70_000, floor_annual=40_000)
        insert_assumption()
        assert bridge(client)["floor_need"] == pytest.approx(40_000 * BRIDGE_YEARS)
