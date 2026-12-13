from datetime import date

import pytest
from fastapi.testclient import TestClient

from sereno.db.connection import connect
from sereno.main import app
from sereno.money import to_cents, to_dollars


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("SERENO_DB_PATH", str(tmp_path / "sereno.db"))
    with TestClient(app) as client:
        yield client


# The insert helpers take dollars and store cents, and the fetch helpers
# read cents back as dollars — the same boundary the API keeps — so test
# bodies stay in the dollars the JSON contract speaks.
def insert_fund(
    name,
    kind="sinking",
    target_amount=None,
    target_date=None,
    monthly_plan=None,
    active=1,
    emoji=None,
    details=None,
):
    conn = connect()
    try:
        cursor = conn.execute(
            "INSERT INTO fund"
            " (name, kind, target_amount, target_date, monthly_plan, active, emoji, details)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                name,
                kind,
                to_cents(target_amount),
                target_date,
                to_cents(monthly_plan),
                active,
                emoji,
                details,
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def insert_fund_entry(fund_id, as_of_date, balance, contribution=0, source=None):
    conn = connect()
    try:
        cursor = conn.execute(
            "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
            " VALUES (?, ?, ?, ?, ?)",
            (fund_id, as_of_date, to_cents(balance), to_cents(contribution), source),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def first_of_month(months_back=0):
    """The 1st of the month months_back before today, ISO — catch-up tests
    date entries relative to the wall clock so they can't drift stale. A
    negative months_back reaches forward, for future-dated top-ups."""
    today = date.today()
    year, month = today.year, today.month - months_back
    while month < 1:
        year, month = year - 1, month + 12
    while month > 12:
        year, month = year + 1, month - 12
    return date(year, month, 1).isoformat()


def fetch_fund_entries(fund_id):
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT as_of_date, balance, contribution FROM fund_entry"
            " WHERE fund_id = ? ORDER BY id",
            (fund_id,),
        ).fetchall()
        return [(row[0], to_dollars(row[1]), to_dollars(row[2])) for row in rows]
    finally:
        conn.close()


def fetch_fund_entries_with_source(fund_id):
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT as_of_date, balance, contribution, source FROM fund_entry"
            " WHERE fund_id = ? ORDER BY id",
            (fund_id,),
        ).fetchall()
        return [(row[0], to_dollars(row[1]), to_dollars(row[2]), row[3]) for row in rows]
    finally:
        conn.close()


class TestGetFunds:
    def test_empty_database_returns_no_funds(self, client):
        response = client.get("/api/funds")
        assert response.status_code == 200
        assert response.json() == []

    def test_returns_the_fund_dimension_rows_ordered_by_id(self, client):
        emergency_id = insert_fund(
            "Emergency fund", target_amount=30000, monthly_plan=500, emoji="🚨"
        )
        pool_id = insert_fund(
            "Pool fund", kind="goal", target_amount=14000, target_date="2027-08-01"
        )
        # Entries dated this month's 1st: the monthly-plan catch-up has
        # nothing further due, so the listed balances stay put.
        insert_fund_entry(emergency_id, first_of_month(), 10000)
        insert_fund_entry(pool_id, first_of_month(), 14000)
        response = client.get("/api/funds")
        assert response.status_code == 200
        assert response.json() == [
            {
                "id": emergency_id,
                "name": "Emergency fund",
                "emoji": "🚨",
                "kind": "sinking",
                "target_amount": 30000,
                "target_date": None,
                "monthly_plan": 500,
                "balance": 10000,
                "note": "$500 / mo · ~3.3 yrs to target",
                "details": None,
            },
            {
                "id": pool_id,
                "name": "Pool fund",
                "emoji": None,
                "kind": "goal",
                "target_amount": 14000,
                "target_date": "2027-08-01",
                "monthly_plan": None,
                "balance": 14000,
                "note": "✓ fully funded — ready to spend",
                "details": None,
            },
        ]

    def test_a_fund_carries_its_hand_typed_details(self, client):
        # details is the one hand-typed field: returned exactly as stored,
        # line breaks and all, beside the note that is still derived from
        # the fund's numbers.
        fund_id = insert_fund(
            "Front door",
            target_amount=6000,
            monthly_plan=250,
            details="Estimate A — $4,200\nEstimate B — $5,100",
        )
        insert_fund_entry(fund_id, first_of_month(), 1000)
        (fund,) = client.get("/api/funds").json()
        assert fund["details"] == "Estimate A — $4,200\nEstimate B — $5,100"
        assert fund["note"] == "$250 / mo · ~1.7 yrs to target"

    def test_omits_inactive_funds(self, client):
        insert_fund("Old fund", active=0)
        active_id = insert_fund("Bike fund", kind="goal", target_amount=10000)
        response = client.get("/api/funds")
        assert [fund["id"] for fund in response.json()] == [active_id]

    def test_a_fund_without_entries_has_a_zero_balance(self, client):
        insert_fund("House maintenance", target_amount=30000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 0
        assert fund["note"] == "$30,000 to target · add a monthly plan"

    def test_the_latest_entry_wins(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, "2026-06-01", 10000)
        insert_fund_entry(fund_id, "2026-04-01", 8000)
        insert_fund_entry(fund_id, "2026-05-01", 9000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10000

    def test_same_day_entries_break_the_tie_by_insertion_order(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, "2026-06-01", 10000)
        insert_fund_entry(fund_id, "2026-06-01", 10500)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10500

    def test_an_open_ended_fund_notes_its_monthly_plan(self, client):
        fund_id = insert_fund("Travel fund", monthly_plan=300)
        insert_fund_entry(fund_id, first_of_month(), 4200)
        (fund,) = client.get("/api/funds").json()
        assert fund["note"] == "$300 / mo · open-ended"


class TestCreateFund:
    def test_a_blank_target_date_creates_a_sinking_fund(self, client):
        response = client.post(
            "/api/funds",
            json={"name": "House maintenance", "target_amount": 30000, "monthly_plan": 180},
        )
        assert response.status_code == 201
        fund = response.json()
        assert fund["name"] == "House maintenance"
        assert fund["kind"] == "sinking"
        assert fund["target_amount"] == 30000
        assert fund["target_date"] is None
        assert fund["monthly_plan"] == 180
        assert fund["balance"] == 0

    def test_a_target_date_creates_a_goal(self, client):
        response = client.post(
            "/api/funds",
            json={"name": "Pool fund", "target_amount": 14000, "target_date": "2027-08-01"},
        )
        assert response.status_code == 201
        fund = response.json()
        assert fund["kind"] == "goal"
        assert fund["target_date"] == "2027-08-01"

    def test_a_blank_target_creates_an_open_ended_fund(self, client):
        response = client.post("/api/funds", json={"name": "Travel fund", "monthly_plan": 300})
        assert response.status_code == 201
        fund = response.json()
        assert fund["kind"] == "sinking"
        assert fund["target_amount"] is None
        assert fund["note"] == "$300 / mo · open-ended"

    def test_the_created_fund_shows_up_in_the_listing(self, client):
        created = client.post("/api/funds", json={"name": "Bike fund"}).json()
        listed = client.get("/api/funds").json()
        assert [fund["id"] for fund in listed] == [created["id"]]

    def test_creating_a_fund_appends_an_anchor_entry(self, client):
        # A fund's history starts at creation: the zero entry anchors the
        # monthly-plan catch-up even before any saved amount is posted.
        response = client.post("/api/funds", json={"name": "Travel fund", "monthly_plan": 300})
        fund_id = response.json()["id"]
        assert fetch_fund_entries(fund_id) == [(date.today().isoformat(), 0, 0)]

    def test_persists_the_emoji(self, client):
        response = client.post("/api/funds", json={"name": "Pool fund", "emoji": "🏊"})
        assert response.status_code == 201
        assert response.json()["emoji"] == "🏊"
        (fund,) = client.get("/api/funds").json()
        assert fund["emoji"] == "🏊"

    def test_an_omitted_emoji_is_null(self, client):
        response = client.post("/api/funds", json={"name": "Pool fund"})
        assert response.status_code == 201
        assert response.json()["emoji"] is None

    def test_persists_the_details(self, client):
        details = "Estimate A — $4,200\nEstimate B — $5,100"
        response = client.post("/api/funds", json={"name": "Front door", "details": details})
        assert response.status_code == 201
        assert response.json()["details"] == details
        (fund,) = client.get("/api/funds").json()
        assert fund["details"] == details

    def test_omitted_details_are_null(self, client):
        response = client.post("/api/funds", json={"name": "Front door"})
        assert response.status_code == 201
        assert response.json()["details"] is None

    def test_strips_the_whitespace_around_the_details(self, client):
        # The edges are trimmed; the line breaks inside are the list.
        response = client.post(
            "/api/funds",
            json={"name": "Subscriptions", "details": "\n  Music — $11\nMaps — $4  \n"},
        )
        assert response.status_code == 201
        assert response.json()["details"] == "Music — $11\nMaps — $4"

    @pytest.mark.parametrize("blank", ["", "  \n "])
    def test_blank_details_are_stored_as_null(self, client, blank):
        # Nothing typed is no details at all, never an empty string the
        # card would have to tell apart from null.
        client.post("/api/funds", json={"name": "Reference", "details": "Estimate A — $4,200"})
        response = client.post("/api/funds", json={"name": "Front door", "details": blank})
        assert response.status_code == 201
        assert response.json()["details"] is None
        reference, fund = client.get("/api/funds").json()
        assert reference["details"] == "Estimate A — $4,200"
        assert fund["details"] is None

    def test_rejects_a_non_positive_target(self, client):
        response = client.post("/api/funds", json={"name": "Bad fund", "target_amount": 0})
        assert response.status_code == 422

    def test_rejects_a_negative_monthly_plan(self, client):
        response = client.post("/api/funds", json={"name": "Bad fund", "monthly_plan": -5})
        assert response.status_code == 422

    def test_rejects_a_blank_name(self, client):
        response = client.post("/api/funds", json={"name": ""})
        assert response.status_code == 422


class TestCreateFundEntry:
    def test_appends_a_dated_balance_row(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        response = client.post(
            "/api/fund-entries",
            json={"fund_id": fund_id, "as_of_date": "2026-06-01", "balance": 10000},
        )
        assert response.status_code == 201
        entry = response.json()
        assert entry["fund_id"] == fund_id
        assert entry["as_of_date"] == "2026-06-01"
        assert entry["balance"] == 10000
        assert entry["contribution"] == 0

    def test_a_later_entry_becomes_the_balance_and_history_is_kept(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        client.post(
            "/api/fund-entries",
            json={"fund_id": fund_id, "as_of_date": "2026-05-01", "balance": 9000},
        )
        client.post(
            "/api/fund-entries",
            json={
                "fund_id": fund_id,
                "as_of_date": "2026-06-01",
                "balance": 10000,
                "contribution": 1000,
            },
        )
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10000
        conn = connect()
        try:
            (count,) = conn.execute(
                "SELECT COUNT(*) FROM fund_entry WHERE fund_id = ?", (fund_id,)
            ).fetchone()
        finally:
            conn.close()
        assert count == 2

    def test_an_unknown_fund_is_a_404(self, client):
        response = client.post(
            "/api/fund-entries",
            json={"fund_id": 999, "as_of_date": "2026-06-01", "balance": 10000},
        )
        assert response.status_code == 404

    def test_rejects_a_negative_balance(self, client):
        fund_id = insert_fund("Emergency fund")
        response = client.post(
            "/api/fund-entries",
            json={"fund_id": fund_id, "as_of_date": "2026-06-01", "balance": -1},
        )
        assert response.status_code == 422


class TestMonthlyPlanCatchUp:
    def test_a_read_applies_the_missed_contribution(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 10000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10500
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(1), 10000, 0, None),
            (first_of_month(0), 10500, 500, "monthly_plan"),
        ]

    def test_a_second_read_appends_nothing(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 10000)
        client.get("/api/funds")
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10500
        assert len(fetch_fund_entries_with_source(fund_id)) == 2

    def test_racing_reads_append_one_contribution_per_month(self, client, monkeypatch):
        # Two parallel first-of-month requests (the dashboard fires
        # /api/budget-month and /api/funds together on mount) can both
        # read the fund's anchor before either commits, so both conclude
        # the month is due. The interleave is reproduced deterministically
        # in one thread: the loser's run pauses after its anchor read
        # while the winner runs the whole catch-up and commits, then the
        # loser proceeds — its insert must be a silent no-op, never a
        # second contribution.
        from sereno.api import funds as funds_api

        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 10000)
        real_due_months = funds_api.due_contribution_months
        winner = connect()
        loser = connect()
        raced = False

        def race_once(*, anchor, today):
            nonlocal raced
            if not raced:
                raced = True
                funds_api.apply_monthly_plans(winner, today)
            return real_due_months(anchor=anchor, today=today)

        monkeypatch.setattr(funds_api, "due_contribution_months", race_once)
        try:
            funds_api.apply_monthly_plans(loser, date.today())
        finally:
            winner.close()
            loser.close()
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(1), 10000, 0, None),
            (first_of_month(0), 10500, 500, "monthly_plan"),
        ]
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10500

    def test_every_missed_month_catches_up(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=100)
        insert_fund_entry(fund_id, first_of_month(3), 1000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 1300
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 1000, 0, None),
            (first_of_month(2), 1100, 100, "monthly_plan"),
            (first_of_month(1), 1200, 100, "monthly_plan"),
            (first_of_month(0), 1300, 100, "monthly_plan"),
        ]

    def test_a_fund_without_a_plan_is_untouched(self, client):
        fund_id = insert_fund("Pool fund", target_amount=14000)
        insert_fund_entry(fund_id, first_of_month(1), 5000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 5000
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_an_archived_fund_is_untouched(self, client):
        fund_id = insert_fund("Old fund", monthly_plan=500, active=0)
        insert_fund_entry(fund_id, first_of_month(1), 1000)
        assert client.get("/api/funds").json() == []
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_a_drawdown_on_the_first_does_not_hide_the_due_contribution(self, client):
        # The spend entry is not a contribution: the schedule anchors on the
        # latest planned or hand-entered row, while the appended balance
        # still builds on the drawdown the spend left behind.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 1000)
        insert_fund_entry(fund_id, first_of_month(0), 800, contribution=-200, source="spend")
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 1300
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            first_of_month(0),
            1300,
            500,
            "monthly_plan",
        )

    def test_a_top_up_on_the_first_does_not_hide_the_due_contribution(self, client):
        # A one-off dated exactly on a 1st would otherwise become the
        # catch-up anchor and stand for the month, silently swallowing
        # the planned contribution. Due plans are applied before the
        # top-up lands, so the contribution is written first and the
        # top-up anchors after it.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 1000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up",
            json={"amount": 250, "as_of_date": first_of_month(0)},
        )
        assert response.status_code == 201
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 1750
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(1), 1000, 0, None),
            (first_of_month(0), 1500, 500, "monthly_plan"),
            (first_of_month(0), 1750, 250, "top_up"),
        ]

    def test_a_future_dated_top_up_applies_plans_through_its_date(self, client):
        # The catch-up runs through the top-up's date, not just today: a
        # release dated into a coming month writes that month's planned
        # contribution first, so the plan can never be silently
        # swallowed when the month arrives.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(0), 1000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up",
            json={"amount": -200, "as_of_date": first_of_month(-1)},
        )
        assert response.status_code == 201
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(0), 1000, 0, None),
            (first_of_month(-1), 1500, 500, "monthly_plan"),
            (first_of_month(-1), 1300, -200, "top_up"),
        ]

    def test_a_fund_with_no_entries_is_skipped(self, client):
        # Direct SQL can create an entry-less fund; with no anchor there is
        # no schedule to catch up. Funds created through the API always
        # carry their creation anchor entry.
        insert_fund("Bare fund", monthly_plan=500)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 0
        assert fetch_fund_entries_with_source(fund["id"]) == []

    def test_a_fund_at_target_receives_no_contribution(self, client):
        # A fully funded goal stops parking money: the plan suspends at the
        # target instead of contributing forever.
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 10000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10000
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_a_fund_above_target_receives_no_contribution(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 12000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 12000
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_the_final_contribution_caps_at_the_remaining_amount(self, client):
        # The fund lands exactly on target, never past it — "fully funded"
        # means exactly funded, and no extra money gets parked.
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 9800)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10000
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(1), 9800, 0, None),
            (first_of_month(0), 10000, 200, "monthly_plan"),
        ]

    def test_the_catch_up_stops_once_the_target_is_reached(self, client):
        # A multi-month catch-up caps the crossing month and appends nothing
        # for the months after it.
        fund_id = insert_fund("Emergency fund", target_amount=1150, monthly_plan=100)
        insert_fund_entry(fund_id, first_of_month(3), 1000)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 1150
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 1000, 0, None),
            (first_of_month(2), 1100, 100, "monthly_plan"),
            (first_of_month(1), 1150, 50, "monthly_plan"),
        ]

    def test_an_open_ended_fund_keeps_funding(self, client):
        # No target means no finish line: the stop never applies to an
        # open-ended fund.
        fund_id = insert_fund("Travel fund", monthly_plan=300)
        insert_fund_entry(fund_id, first_of_month(1), 4200)
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 4500
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            first_of_month(0),
            4500,
            300,
            "monthly_plan",
        )

    def test_a_drawdown_after_months_at_target_resumes_funding_forward(self, client):
        # Months spent at target are forgiven, not owed: after a drawdown
        # the plan resumes from the drawdown month forward at its normal
        # pace. Backfilling the quiet months would date contribution rows
        # before the spend row, where the date-ordered balance query never
        # sees them — charged to past budget months, invisible in the fund.
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(3), 10000)
        insert_fund_entry(fund_id, first_of_month(0), 9000, contribution=-1000, source="spend")
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 9500
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 10000, 0, None),
            (first_of_month(0), 9000, -1000, "spend"),
            (first_of_month(0), 9500, 500, "monthly_plan"),
        ]


class TestUpdateFund:
    def test_revises_the_monthly_plan_in_place(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 1000})
        assert response.status_code == 200
        fund = response.json()
        assert fund["id"] == fund_id
        assert fund["monthly_plan"] == 1000
        assert fund["note"] == "$1,000 / mo · ~1.7 yrs to target"
        (listed,) = client.get("/api/funds").json()
        assert listed["monthly_plan"] == 1000

    def test_a_revised_plan_first_settles_the_months_due_under_the_old_one(self, client):
        # No read has funded the last two 1sts yet. Each was due under the
        # plan in force that day, so both land at the old $500 before the
        # new plan is written — the lazy catch-up would otherwise price
        # them at whatever plan is stored when it next runs.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(2), 10000)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 1000})
        assert response.status_code == 200
        assert response.json()["balance"] == 11000
        (listed,) = client.get("/api/funds").json()
        assert listed["balance"] == 11000
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(2), 10000, 0, None),
            (first_of_month(1), 10500, 500, "monthly_plan"),
            (first_of_month(0), 11000, 500, "monthly_plan"),
        ]

    @pytest.mark.parametrize("paused_plan", [None, 0])
    def test_a_paused_plan_first_settles_the_months_due_before_the_pause(self, client, paused_plan):
        # Setting the plan to blank pauses funding without archiving: the
        # fund keeps its balance and drops out of the monthly catch-up.
        # The months already due were owed before the pause, so they land
        # first — a paused fund is skipped by the catch-up, and a later
        # resume forgives whatever the pause left unfunded.
        fund_id = insert_fund("Travel fund", monthly_plan=300)
        insert_fund_entry(fund_id, first_of_month(2), 4200)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": paused_plan})
        assert response.status_code == 200
        fund = response.json()
        assert fund["monthly_plan"] is None
        assert fund["balance"] == 4800
        (listed,) = client.get("/api/funds").json()
        assert listed["balance"] == 4800
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(2), 4200, 0, None),
            (first_of_month(1), 4500, 300, "monthly_plan"),
            (first_of_month(0), 4800, 300, "monthly_plan"),
        ]

    def test_a_zero_plan_is_stored_as_null(self, client):
        # 0 and blank both mean "no plan": normalizing keeps "$0 / mo" from
        # ever rendering and makes pause a single state.
        fund_id = insert_fund("Travel fund", monthly_plan=300)
        insert_fund_entry(fund_id, first_of_month(), 4200)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 0})
        assert response.status_code == 200
        assert response.json()["monthly_plan"] is None

    def test_the_entry_history_is_untouched(self, client):
        # The fund row is a dimension, like a category rename: revising the
        # plan never touches the append-only fund_entry history.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 250})
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(), 10000, 0, None),
        ]

    def test_renames_the_fund_in_place(self, client):
        # name and emoji are inert display fields on a dimension row: a
        # rename never touches the entries that hang off the fund.
        fund_id = insert_fund("Emergancy fund", target_amount=30000, emoji="🚨")
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.put(
            f"/api/funds/{fund_id}", json={"name": "Emergency fund", "emoji": "🛟"}
        )
        assert response.status_code == 200
        fund = response.json()
        assert fund["name"] == "Emergency fund"
        assert fund["emoji"] == "🛟"
        (listed,) = client.get("/api/funds").json()
        assert listed["name"] == "Emergency fund"
        assert listed["emoji"] == "🛟"

    def test_a_plan_only_update_leaves_the_name_and_emoji_untouched(self, client):
        # Every field is optional, so the plan-only body the funds screen
        # sent before this endpoint learned to rename stays valid.
        fund_id = insert_fund("Travel fund", monthly_plan=300, emoji="✈️")
        insert_fund_entry(fund_id, first_of_month(), 4200)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 500})
        assert response.status_code == 200
        fund = response.json()
        assert fund["name"] == "Travel fund"
        assert fund["emoji"] == "✈️"
        assert fund["monthly_plan"] == 500

    def test_a_name_only_update_leaves_the_plan_untouched(self, client):
        # The mirror of the above: an absent monthly_plan means "leave it",
        # not "pause it" — a rename must not stop the fund's funding.
        fund_id = insert_fund("Travel fund", monthly_plan=300)
        insert_fund_entry(fund_id, first_of_month(), 4200)
        response = client.put(f"/api/funds/{fund_id}", json={"name": "Japan fund"})
        assert response.status_code == 200
        assert response.json()["monthly_plan"] == 300

    def test_a_null_emoji_clears_it(self, client):
        # An explicit null clears the emoji; only omitting the field leaves
        # it alone. The funds screen's blank emoji option sends the null.
        fund_id = insert_fund("Travel fund", emoji="✈️")
        insert_fund_entry(fund_id, first_of_month(), 4200)
        response = client.put(f"/api/funds/{fund_id}", json={"emoji": None})
        assert response.status_code == 200
        assert response.json()["emoji"] is None

    def test_revises_the_details_in_place(self, client):
        # details is an inert field on the dimension row, like the name:
        # a details-only edit leaves the plan, the target and the entry
        # history exactly as they were — nothing is settled or re-anchored.
        fund_id = insert_fund("Front door", target_amount=6000, monthly_plan=250)
        insert_fund_entry(fund_id, first_of_month(), 1000)
        details = "Estimate A — $4,200\nEstimate B — $5,100"
        response = client.put(f"/api/funds/{fund_id}", json={"details": details})
        assert response.status_code == 200
        fund = response.json()
        assert fund["details"] == details
        assert fund["name"] == "Front door"
        assert fund["target_amount"] == 6000
        assert fund["monthly_plan"] == 250
        (listed,) = client.get("/api/funds").json()
        assert listed["details"] == details
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(), 1000, 0, None),
        ]

    def test_an_update_without_details_leaves_them_untouched(self, client):
        # An absent details key means "leave it", the same partial-update
        # rule the name and the plan follow — a plan edit never wipes the
        # typed context.
        fund_id = insert_fund("Subscriptions", monthly_plan=40, details="Music — $11\nMaps — $4")
        insert_fund_entry(fund_id, first_of_month(), 120)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 45})
        assert response.status_code == 200
        assert response.json()["details"] == "Music — $11\nMaps — $4"

    @pytest.mark.parametrize("cleared", [None, "", "  \n "])
    def test_null_or_blank_details_clear_them(self, client, cleared):
        # An explicit null clears the details, and so does a blank value —
        # the funds screen's emptied textarea — never an empty string.
        fund_id = insert_fund("Subscriptions", details="Music — $11\nMaps — $4")
        insert_fund_entry(fund_id, first_of_month(), 120)
        response = client.put(f"/api/funds/{fund_id}", json={"details": cleared})
        assert response.status_code == 200
        assert response.json()["details"] is None
        (listed,) = client.get("/api/funds").json()
        assert listed["details"] is None

    def test_strips_the_whitespace_around_revised_details(self, client):
        fund_id = insert_fund("Subscriptions")
        insert_fund_entry(fund_id, first_of_month(), 120)
        response = client.put(
            f"/api/funds/{fund_id}", json={"details": "\n  Music — $11\nMaps — $4  \n"}
        )
        assert response.status_code == 200
        assert response.json()["details"] == "Music — $11\nMaps — $4"

    def test_rejects_a_blank_name(self, client):
        fund_id = insert_fund("Emergency fund")
        response = client.put(f"/api/funds/{fund_id}", json={"name": "   "})
        assert response.status_code == 422

    def test_a_rename_leaves_the_entry_history_untouched(self, client):
        fund_id = insert_fund("Emergancy fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        client.put(f"/api/funds/{fund_id}", json={"name": "Emergency fund"})
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(), 10000, 0, None),
        ]

    def test_rejects_a_negative_plan(self, client):
        fund_id = insert_fund("Emergency fund", monthly_plan=500)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": -5})
        assert response.status_code == 422

    def test_an_unknown_fund_is_a_404(self, client):
        response = client.put("/api/funds/999", json={"monthly_plan": 100})
        assert response.status_code == 404

    def test_revises_the_target_in_place(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": 40000})
        assert response.status_code == 200
        fund = response.json()
        assert fund["target_amount"] == 40000
        assert fund["note"] == "$500 / mo · ~5.0 yrs to target"
        (listed,) = client.get("/api/funds").json()
        assert listed["target_amount"] == 40000

    def test_raising_the_target_reopens_a_fully_funded_fund(self, client):
        # A fund that reached its target is no longer done once the finish
        # line moves: the note counts the new remainder.
        fund_id = insert_fund("Bike fund", target_amount=10000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": 15000})
        assert response.status_code == 200
        fund = response.json()
        assert fund["balance"] == 10000
        assert fund["note"] == "$5,000 to target · add a monthly plan"

    def test_lowering_the_target_below_the_balance_reads_fully_funded(self, client):
        # The balance past the new target stays parked — a lower target
        # releases nothing, it only moves the finish line behind the fund.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": 8000})
        assert response.status_code == 200
        fund = response.json()
        assert fund["target_amount"] == 8000
        assert fund["balance"] == 10000
        assert fund["note"] == "✓ fully funded — ready to spend"
        (listed,) = client.get("/api/funds").json()
        assert listed["balance"] == 10000
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(), 10000, 0, None),
        ]

    def test_a_null_target_makes_the_fund_open_ended(self, client):
        # An explicit null clears the target, the way a blank target
        # creates an open-ended fund; only omitting the field keeps it.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": None})
        assert response.status_code == 200
        fund = response.json()
        assert fund["target_amount"] is None
        assert fund["note"] == "$500 / mo · open-ended"

    def test_a_target_with_cents_round_trips(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": 1234.56})
        assert response.status_code == 200
        assert response.json()["target_amount"] == 1234.56
        (listed,) = client.get("/api/funds").json()
        assert listed["target_amount"] == 1234.56

    @pytest.mark.parametrize("target", [0, -5])
    def test_rejects_a_non_positive_target(self, client, target):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": target})
        assert response.status_code == 422

    def test_a_plan_only_update_leaves_the_target_untouched(self, client):
        # An absent target_amount means "leave it", not "open-ended" — the
        # null that clears a target has to be sent.
        fund_id = insert_fund("Emergency fund", target_amount=30000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 250})
        assert response.status_code == 200
        assert response.json()["target_amount"] == 30000

    def test_a_raised_target_funds_forward_not_back(self, client):
        # The catch-up reads the target each time it runs, so a raised one
        # would make every month the fund sat at the old target look owed.
        # Those months stay forgiven: the revision restates the balance
        # today, and the plan resumes from the next 1st.
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(3), 10000)
        client.get("/api/funds")
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": 15000})
        assert response.status_code == 200
        fund = response.json()
        assert fund["balance"] == 10000
        assert fund["note"] == "$500 / mo · ~10 mo to target"
        (listed,) = client.get("/api/funds").json()
        assert listed["balance"] == 10000
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 10000, 0, None),
            (date.today().isoformat(), 10000, 0, None),
        ]
        # The restatement moves nothing, so the fund log never shows it.
        assert client.get("/api/fund-entries", params={"fund_id": fund_id}).json() == []

    def test_a_cleared_target_funds_forward_not_back(self, client):
        # Open-ended has no finish line at all — the same leak, uncapped.
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(3), 10000)
        client.get("/api/funds")
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": None})
        assert response.status_code == 200
        assert response.json()["note"] == "$500 / mo · open-ended"
        (listed,) = client.get("/api/funds").json()
        assert listed["balance"] == 10000

    def test_a_raised_target_first_settles_the_months_due_under_the_old_one(self, client):
        # No read has applied this month's contribution yet. It is owed
        # under the target in force on the 1st — capped at the old finish
        # line — and must land before the restatement becomes the anchor
        # and stands for the month.
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(1), 9800)
        response = client.put(f"/api/funds/{fund_id}", json={"target_amount": 15000})
        assert response.status_code == 200
        assert response.json()["balance"] == 10000
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(1), 9800, 0, None),
            (first_of_month(0), 10000, 200, "monthly_plan"),
            (date.today().isoformat(), 10000, 0, None),
        ]

    @pytest.mark.parametrize("target", [10000, 8000])
    def test_a_target_that_does_not_move_away_appends_nothing(self, client, target):
        # The funds screen sends the target with every save, so an
        # untouched one must leave the history alone — and a lower one has
        # no forgiven months to protect.
        fund_id = insert_fund("Emergency fund", target_amount=10000, monthly_plan=500)
        insert_fund_entry(fund_id, first_of_month(3), 10000)
        client.get("/api/funds")
        response = client.put(
            f"/api/funds/{fund_id}", json={"name": "Rainy day fund", "target_amount": target}
        )
        assert response.status_code == 200
        client.get("/api/funds")
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 10000, 0, None),
        ]

    @pytest.mark.parametrize("paused_plan", [None, 0])
    def test_a_resumed_plan_funds_forward_not_back(self, client, paused_plan):
        # A paused fund is skipped by the catch-up, so its anchor never
        # advances: a plan set again would make every paused month look
        # owed. Those months are forgiven, like months spent at target —
        # the resume restates the balance today, and the plan funds from
        # the next 1st. A stored 0 (POST /api/funds keeps one) is the same
        # pause as a NULL.
        fund_id = insert_fund("Travel fund", monthly_plan=paused_plan)
        insert_fund_entry(fund_id, first_of_month(3), 4200)
        response = client.put(f"/api/funds/{fund_id}", json={"monthly_plan": 300})
        assert response.status_code == 200
        assert response.json()["balance"] == 4200
        (listed,) = client.get("/api/funds").json()
        assert listed["balance"] == 4200
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 4200, 0, None),
            (date.today().isoformat(), 4200, 0, None),
        ]
        # The restatement moves nothing, so the fund log never shows it.
        assert client.get("/api/fund-entries", params={"fund_id": fund_id}).json() == []

    def test_a_resume_alongside_a_raised_target_restates_once(self, client):
        # Both edits re-anchor the schedule; one save carrying both needs
        # only the one restatement.
        fund_id = insert_fund("Emergency fund", target_amount=10000)
        insert_fund_entry(fund_id, first_of_month(3), 10000)
        response = client.put(
            f"/api/funds/{fund_id}", json={"target_amount": 15000, "monthly_plan": 500}
        )
        assert response.status_code == 200
        (listed,) = client.get("/api/funds").json()
        assert listed["balance"] == 10000
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 10000, 0, None),
            (date.today().isoformat(), 10000, 0, None),
        ]

    @pytest.mark.parametrize("plan", [None, 0])
    def test_a_plan_that_stays_paused_appends_nothing(self, client, plan):
        # The funds screen sends the plan with every save, so a rename of
        # a paused fund must leave the history alone.
        fund_id = insert_fund("Travel fund")
        insert_fund_entry(fund_id, first_of_month(3), 4200)
        response = client.put(
            f"/api/funds/{fund_id}", json={"name": "Japan fund", "monthly_plan": plan}
        )
        assert response.status_code == 200
        client.get("/api/funds")
        assert fetch_fund_entries_with_source(fund_id) == [
            (first_of_month(3), 4200, 0, None),
        ]


class TestTopUpFund:
    def test_appends_a_top_up_entry_dated_today(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": 250})
        assert response.status_code == 201
        fund = response.json()
        assert fund["id"] == fund_id
        assert fund["balance"] == 10250
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            date.today().isoformat(),
            10250,
            250,
            "top_up",
        )

    def test_the_balance_builds_on_the_latest_entry(self, client):
        # The client sends only the delta — the server computes the new
        # balance from the newest entry, so nobody types an absolute figure.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(1), 8000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        client.post(f"/api/funds/{fund_id}/top-up", json={"amount": 500})
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 10500

    def test_a_dated_top_up_lands_on_the_provided_date(self, client):
        # The date is the whole point of the field: the entry scopes into
        # the calendar month it belongs to — the budget month groups fund
        # entries by substr(as_of_date, 1, 7) — while the balance still
        # builds on the latest entry.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(2), 10000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up",
            json={"amount": 250, "as_of_date": first_of_month(1)},
        )
        assert response.status_code == 201
        assert response.json()["balance"] == 10250
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            first_of_month(1),
            10250,
            250,
            "top_up",
        )

    def test_a_future_dated_top_up_is_accepted(self, client):
        # Funding a coming month from a fund: the release is dated into
        # that month, so its calendar month gains the money, and the fund's
        # balance moves now — the entry is the newest by date either way.
        fund_id = insert_fund("Vacation fund", target_amount=8000)
        insert_fund_entry(fund_id, first_of_month(), 5000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up",
            json={"amount": -500, "as_of_date": first_of_month(-1)},
        )
        assert response.status_code == 201
        assert response.json()["balance"] == 4500
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            first_of_month(-1),
            4500,
            -500,
            "top_up",
        )

    def test_a_date_before_the_latest_entry_is_a_422(self, client):
        # Fund entries snapshot absolute balances resolved newest-first,
        # so an entry slotted behind the latest one would corrupt the
        # chain — the displayed balance would silently exclude it, the
        # same reason expense corrections are dated today. Nothing is
        # appended.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up",
            json={"amount": 250, "as_of_date": first_of_month(1)},
        )
        assert response.status_code == 422
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_a_top_up_dated_the_latest_entrys_own_day_is_allowed(self, client):
        # Same-day entries tie-break by insertion order, so a move dated
        # the latest entry's own day still lands newest — only earlier
        # dates threaten the chain.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up",
            json={"amount": 250, "as_of_date": first_of_month()},
        )
        assert response.status_code == 201
        assert response.json()["balance"] == 10250

    def test_a_plain_top_up_behind_a_future_dated_entry_is_a_422(self, client):
        # The guard applies to the defaulted date too: once a future-dated
        # release exists, an undated top-up would slot mid-chain and the
        # future entry's snapshot would keep reading as the balance.
        fund_id = insert_fund("Vacation fund", target_amount=8000)
        insert_fund_entry(fund_id, first_of_month(-1), 5000)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": 250})
        assert response.status_code == 422
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_the_returned_note_recalculates(self, client):
        fund_id = insert_fund("Bike fund", kind="goal", target_amount=10000)
        insert_fund_entry(fund_id, first_of_month(), 9000)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": 1000})
        assert response.json()["note"] == "✓ fully funded — ready to spend"

    def test_a_negative_amount_releases_part_of_the_balance(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": -400})
        assert response.status_code == 201
        assert response.json()["balance"] == 9600
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            date.today().isoformat(),
            9600,
            -400,
            "top_up",
        )

    def test_a_rollover_source_is_recorded_on_the_entry(self, client):
        # A rollover assigns last month's leftover: the contribution is
        # recorded identically to a top-up, but the source keeps it out of
        # the month's safe-to-spend subtraction, feed, and yearly actual.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up", json={"amount": 250, "source": "rollover"}
        )
        assert response.status_code == 201
        assert response.json()["balance"] == 10250
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            date.today().isoformat(),
            10250,
            250,
            "rollover",
        )

    def test_a_negative_rollover_unassigns(self, client):
        # The mirror of a top-up release: a mis-assigned rollover comes back
        # out as a negative rollover contribution, not a top_up one, so the
        # month's assigned total shrinks without touching the headline.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up", json={"amount": -400, "source": "rollover"}
        )
        assert response.status_code == 201
        assert fetch_fund_entries_with_source(fund_id)[-1] == (
            date.today().isoformat(),
            9600,
            -400,
            "rollover",
        )

    def test_an_unknown_source_is_a_422(self, client):
        # fund_entry has no CHECK constraint on source, so the API gates the
        # accepted values: only the two one-off kinds may be posted here.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 10000)
        response = client.post(
            f"/api/funds/{fund_id}/top-up", json={"amount": 100, "source": "spend"}
        )
        assert response.status_code == 422
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_a_release_beyond_the_balance_is_a_422(self, client):
        # The mirror of the overdraw guard on fund-funded expenses: a fund
        # is an earmark over real cash, so no more can be released than is
        # parked. No entry is appended.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 100)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": -250})
        assert response.status_code == 422
        assert len(fetch_fund_entries_with_source(fund_id)) == 1

    def test_a_release_of_the_full_balance_is_allowed(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, first_of_month(), 100)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": -100})
        assert response.status_code == 201
        assert response.json()["balance"] == 0

    def test_a_full_release_survives_cent_amounts_and_lands_on_zero(self, client):
        # Issue #112's reproduction: chaining 14.82 + 68.57 + 90.89 − 74.95
        # one entry at a time drifted in float storage (99.32999999999997
        # under a displayed $99.33), so releasing the displayed balance was
        # a false 422 and the fund could never be emptied from the UI.
        # Integer cents make every step — and the full release — exact.
        fund_id = insert_fund("Vacation fund")
        for amount in (14.82, 68.57, 90.89):
            assert (
                client.post(f"/api/funds/{fund_id}/top-up", json={"amount": amount}).status_code
                == 201
            )
        response = client.post(
            "/api/expenses",
            json={
                "txn_date": date.today().isoformat(),
                "amount": 74.95,
                "funded_from": "fund",
                "fund_id": fund_id,
            },
        )
        assert response.status_code == 201
        (fund,) = client.get("/api/funds").json()
        assert fund["balance"] == 99.33
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": -99.33})
        assert response.status_code == 201
        assert response.json()["balance"] == 0

    def test_a_zero_amount_is_a_422(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": 0})
        assert response.status_code == 422

    def test_an_unknown_fund_is_a_404(self, client):
        response = client.post("/api/funds/999/top-up", json={"amount": 100})
        assert response.status_code == 404

    def test_an_archived_fund_is_a_422(self, client):
        # An archived fund is invisible everywhere money is displayed, so
        # parking money in one would trim safe-to-spend with no surface
        # showing where it went.
        fund_id = insert_fund("Old fund", active=0)
        response = client.post(f"/api/funds/{fund_id}/top-up", json={"amount": 100})
        assert response.status_code == 422


class TestArchiveFund:
    def test_archives_the_fund_out_of_the_listing(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, "2026-06-01", 10000)
        response = client.post(f"/api/funds/{fund_id}/archive")
        assert response.status_code == 200
        assert client.get("/api/funds").json() == []

    def test_returns_the_archived_fund_with_a_zero_balance(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, "2026-06-01", 10000)
        response = client.post(f"/api/funds/{fund_id}/archive")
        assert response.status_code == 200
        fund = response.json()
        assert fund["id"] == fund_id
        assert fund["balance"] == 0

    def test_the_zeroing_entry_releases_the_balance(self, client):
        # The zeroing entry is a release — a 'top_up' with the whole
        # balance as its negative contribution — so the headline, the
        # activity feed and the funds flow all see the money come back.
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, "2026-06-01", 10000)
        client.post(f"/api/funds/{fund_id}/archive")
        assert fetch_fund_entries_with_source(fund_id) == [
            ("2026-06-01", 10000, 0, None),
            (date.today().isoformat(), 0, -10000, "top_up"),
        ]

    def test_a_zero_balance_fund_gets_no_zeroing_entry(self, client):
        fund_id = insert_fund("Travel fund")
        response = client.post(f"/api/funds/{fund_id}/archive")
        assert response.status_code == 200
        assert fetch_fund_entries(fund_id) == []

    def test_archiving_twice_is_idempotent(self, client):
        fund_id = insert_fund("Emergency fund", target_amount=30000)
        insert_fund_entry(fund_id, "2026-06-01", 10000)
        client.post(f"/api/funds/{fund_id}/archive")
        response = client.post(f"/api/funds/{fund_id}/archive")
        assert response.status_code == 200
        assert fetch_fund_entries(fund_id) == [
            ("2026-06-01", 10000, 0),
            (date.today().isoformat(), 0, -10000),
        ]

    def test_an_unknown_fund_is_a_404(self, client):
        response = client.post("/api/funds/999/archive")
        assert response.status_code == 404
