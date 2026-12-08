"""GET /api/forecast: the longevity simulation fed by live buckets and
the stored planning config. Spend defaults to the plan's annual
target, return, inflation, and ETH growth to the assumptions row, and
Social Security to the per-person stored rows; ?spend=, ?return_pct=,
?inflation_pct=, ?eth_growth_pct=, ?ss_you=, ?ss_spouse=, and
?ss_start= override
transiently (the Forecast screen's sliders never persist). The
response carries the full series, the run-out age, the age-100
balance, and the sensitivity table — whole percentages of the latest
net worth from 2% to 6%, each rounded to the nearest $1,000 and
simulated at the resolved assumptions. Null until a tax year,
balances, a spend target, and return/inflation figures exist.
"""

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from sereno.db.connection import connect
from sereno.main import app
from sereno.money import to_cents

TODAY = date.today()

# Mirrors the backend's sanitized BIRTHDATE constant (January 1, 1988 —
# not a real birthday): with a Jan-1 birthdate the derived current age
# is simply the year difference.
START_AGE = TODAY.year - 1988

# The seed's 2026 MFJ brackets
BRACKETS_JSON = json.dumps(
    [
        {"rate": 0.10, "upto": 24_800},
        {"rate": 0.12, "upto": 100_800},
        {"rate": 0.22, "upto": 211_400},
        {"rate": 0.24, "upto": None},
    ]
)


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


def insert_spend_plan(annual_target=45_000):
    return execute(
        "INSERT INTO spend_plan (effective_date, annual_target) VALUES (?, ?)",
        (TODAY.isoformat(), annual_target),
    )


def insert_assumption(return_pct=7, inflation_pct=3, eth_growth_pct=None, staking_yield_pct=None):
    return execute(
        "INSERT INTO assumption"
        " (effective_date, return_pct, inflation_pct, eth_growth_pct, staking_yield_pct)"
        " VALUES (?, ?, ?, ?, ?)",
        (TODAY.isoformat(), return_pct, inflation_pct, eth_growth_pct, staking_yield_pct),
    )


def insert_tax_param(
    tax_year=None,
    ltcg_0_ceiling=98_900,
    std_deduction=30_000,
    brackets=BRACKETS_JSON,
    state_treatment="NONE",
    state_brackets=None,
    state_std_deduction=None,
):
    return execute(
        "INSERT INTO tax_param (tax_year, ltcg_0_ceiling, std_deduction, ordinary_brackets,"
        " state_treatment, state_brackets, state_std_deduction)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            tax_year or TODAY.year,
            ltcg_0_ceiling,
            std_deduction,
            brackets,
            state_treatment,
            state_brackets,
            state_std_deduction,
        ),
    )


def insert_account(name, kind, *, tax_treatment="LTCG", priority=None, access_age=None, owner=None):
    return execute(
        "INSERT INTO account (name, kind, tax_treatment, owner, is_liability, is_investable,"
        " withdrawal_priority, access_age) VALUES (?, ?, ?, ?, 0, 1, ?, ?)",
        (name, kind, tax_treatment, owner, priority, access_age),
    )


def insert_balance(account_id, balance_usd, *, cost_basis=None):
    return execute(
        "INSERT INTO balance_entry (account_id, as_of_date, balance_usd, cost_basis)"
        " VALUES (?, ?, ?, ?)",
        (account_id, TODAY.isoformat(), to_cents(balance_usd), cost_basis),
    )


def insert_social_security(person="you", start_age=67, monthly_amount=2_500):
    return execute(
        "INSERT INTO social_security (person, effective_date, start_age, monthly_amount)"
        " VALUES (?, ?, ?, ?)",
        (person, TODAY.isoformat(), start_age, monthly_amount),
    )


def seed_portfolio(eth_balance=400_000):
    """The handoff's three buckets — 1.5M of net worth at the default."""
    eth = insert_account("Ethereum", "eth", priority=1)
    insert_balance(eth, eth_balance, cost_basis=4_000)
    brokerage = insert_account("VFIAX", "brokerage_fund", priority=2)
    insert_balance(brokerage, 600_000, cost_basis=480_000)
    retirement = insert_account(
        "Retirement", "401k", tax_treatment="ORDINARY", priority=3, access_age=59.5
    )
    insert_balance(retirement, 500_000)


STATE_BRACKETS_JSON = json.dumps([{"rate": 0.05, "upto": None}])


def seed_config(eth_growth_pct=None, staking_yield_pct=None, brackets=BRACKETS_JSON, **state):
    insert_spend_plan(annual_target=45_000)
    insert_assumption(
        return_pct=7,
        inflation_pct=3,
        eth_growth_pct=eth_growth_pct,
        staking_yield_pct=staking_yield_pct,
    )
    insert_tax_param(brackets=brackets, **state)


def year_at(age):
    """The calendar year a given age is reached, mirroring the API's
    year ↔ age mapping off the Jan-1 birthdate."""
    return TODAY.year + (age - START_AGE)


class TestPrerequisites:
    def test_returns_null_without_tax_params(self, client):
        seed_portfolio()
        insert_spend_plan()
        insert_assumption()
        response = client.get("/api/forecast")
        assert response.status_code == 200
        assert response.json() is None

    def test_returns_null_without_any_balances(self, client):
        seed_config()
        response = client.get("/api/forecast")
        assert response.status_code == 200
        assert response.json() is None

    def test_returns_null_without_a_spend_plan_or_spend_query(self, client):
        seed_portfolio()
        insert_assumption()
        insert_tax_param()
        assert client.get("/api/forecast").json() is None

    def test_a_spend_query_stands_in_for_the_missing_plan(self, client):
        seed_portfolio()
        insert_assumption()
        insert_tax_param()
        body = client.get("/api/forecast", params={"spend": 45_000}).json()
        assert body is not None
        assert body["spend"] == 45_000.0
        assert body["annual_target"] is None

    def test_returns_null_without_assumptions(self, client):
        seed_portfolio()
        insert_spend_plan()
        insert_tax_param()
        assert client.get("/api/forecast").json() is None

    def test_rate_queries_stand_in_for_missing_assumptions(self, client):
        seed_portfolio()
        insert_spend_plan()
        insert_tax_param()
        params = {"return_pct": 7, "inflation_pct": 3}
        body = client.get("/api/forecast", params=params).json()
        assert body is not None
        assert body["return_pct"] == 7.0
        assert body["inflation_pct"] == 3.0

    def test_rejects_a_non_positive_spend(self, client):
        assert client.get("/api/forecast", params={"spend": 0}).status_code == 422


class TestForecast:
    def test_the_start_age_derives_from_the_birthdate(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["start_age"] == START_AGE
        assert body["series"][0]["age"] == START_AGE

    def test_the_full_forecast_with_seeded_config(self, client):
        seed_portfolio()
        seed_config()
        insert_social_security(person="you", start_age=67, monthly_amount=2_500)
        insert_social_security(person="spouse", start_age=67, monthly_amount=2_000)
        response = client.get("/api/forecast")
        assert response.status_code == 200
        body = response.json()
        assert body["spend"] == 45_000.0
        assert body["annual_target"] == 45_000.0
        assert body["return_pct"] == 7.0
        assert body["inflation_pct"] == 3.0
        assert body["ss_you"] == 2_500.0
        assert body["ss_spouse"] == 2_000.0
        assert body["ss_start"] == 67.0
        assert body["tax_year"] == TODAY.year

        assert [point["age"] for point in body["series"]] == list(range(START_AGE, 101))
        # The first point is January 1 of this year — today's actual
        # balances, before any growth.
        first = body["series"][0]
        assert first["eth"] == pytest.approx(400_000)
        assert first["brokerage"] == pytest.approx(600_000)
        assert first["retirement"] == pytest.approx(500_000)
        assert first["ss_income"] == 0.0
        assert body["series"][67 - START_AGE]["ss_income"] == pytest.approx(54_000)

        # 45,000 against 1.5M growing 4% real: the money outlasts 100.
        assert body["run_out_age"] is None
        assert body["balance_at_100"] > 0

    def test_the_series_reflects_the_sourcing_waterfall(self, client):
        # Age 38 grows, stakes 3,000 (ETH > 50k), and sells the 42,000
        # gap out of ETH inside the headroom; age 39 opens on what is
        # left.
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["series"][1]["eth"] == pytest.approx(400_000 * 1.04 - 45_000)
        assert body["series"][1]["brokerage"] == pytest.approx(600_000 * 1.04)

    def test_rate_overrides_change_the_simulation(self, client):
        seed_portfolio()
        seed_config()
        # A 0% real rate holds the untouched brokerage flat into age
        # 39, where the stored 7 − 3 would have grown it 4%. The first
        # point is today's balance under any rate, so it cannot tell
        # the two apart.
        params = {"return_pct": 3, "inflation_pct": 3}
        body = client.get("/api/forecast", params=params).json()
        assert body["series"][1]["brokerage"] == pytest.approx(600_000)

    def test_a_heavy_spend_override_runs_the_money_out(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast", params={"spend": 200_000}).json()
        assert body["annual_target"] == 45_000.0
        assert body["spend"] == 200_000.0
        assert body["run_out_age"] is not None

    def test_ss_overrides_replace_the_stored_benefits(self, client):
        seed_portfolio()
        seed_config()
        insert_social_security(person="you", start_age=67, monthly_amount=2_500)
        insert_social_security(person="spouse", start_age=67, monthly_amount=2_000)
        params = {"ss_you": 1_500, "ss_spouse": 1_400, "ss_start": 62}
        body = client.get("/api/forecast", params=params).json()
        assert body["ss_you"] == 1_500.0
        assert body["ss_spouse"] == 1_400.0
        assert body["ss_start"] == 62.0
        assert body["series"][61 - START_AGE]["ss_income"] == 0.0
        assert body["series"][62 - START_AGE]["ss_income"] == pytest.approx(34_800)

    def test_the_stored_staking_yield_funds_part_of_the_gap(self, client):
        # 3% of the grown ETH bucket pays part of the 45,000 target, so
        # ETH covers only the remainder of the gap.
        seed_portfolio()
        seed_config(staking_yield_pct=3)
        body = client.get("/api/forecast").json()
        grown = 400_000 * 1.04
        assert body["series"][1]["eth"] == pytest.approx(grown - (45_000 - grown * 0.03))

    def test_no_stored_yield_models_no_staking_income(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["series"][1]["eth"] == pytest.approx(400_000 * 1.04 - 45_000)

    def test_staking_yield_echoes_null_without_a_stored_value(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["staking_yield_pct"] is None

    def test_a_staking_yield_query_overrides_the_stored_rate(self, client):
        # 6% of the grown stake against the stored 3%: twice the income,
        # so ETH covers that much less of the year's gap.
        seed_portfolio()
        seed_config(staking_yield_pct=3)
        body = client.get("/api/forecast", params={"staking_yield_pct": 6}).json()
        assert body["staking_yield_pct"] == 6.0
        grown = 400_000 * 1.04
        assert body["series"][1]["eth"] == pytest.approx(grown - (45_000 - grown * 0.06))

    def test_eth_growth_echoes_null_without_a_stored_value(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["eth_growth_pct"] is None

    def test_the_stored_eth_growth_rate_drives_the_eth_bucket(self, client):
        # 15% nominal − 3% inflation = 12% real for ETH; the brokerage
        # keeps the blended 4%. Age 39 opens on that growth less the
        # 42,000 gap ETH covered.
        seed_portfolio()
        seed_config(eth_growth_pct=15)
        body = client.get("/api/forecast").json()
        assert body["eth_growth_pct"] == 15.0
        assert body["series"][1]["eth"] == pytest.approx(400_000 * 1.12 - 45_000)
        assert body["series"][1]["brokerage"] == pytest.approx(600_000 * 1.04)

    def test_an_eth_growth_query_overrides_the_stored_rate(self, client):
        # 3% nominal against 3% inflation: ETH holds flat this year, so
        # age 39 opens on today's balance less the 42,000 gap.
        seed_portfolio()
        seed_config(eth_growth_pct=15)
        params = {"eth_growth_pct": 3}
        body = client.get("/api/forecast", params=params).json()
        assert body["eth_growth_pct"] == 3.0
        assert body["series"][1]["eth"] == pytest.approx(400_000 - 45_000)

    def test_without_ss_rows_the_benefits_default_to_zero(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["ss_you"] == 0.0
        assert body["ss_spouse"] == 0.0
        assert body["ss_start"] == 67.0
        assert all(point["ss_income"] == 0 for point in body["series"])


class TestWarnings:
    """A null in the tax config is a legitimate engine default, not an
    error — but every simulated year inherits it, so a plan whose
    post-59½ decades draw an untaxed 401(k) must say so."""

    def test_missing_brackets_flag_ordinary_income_as_untaxed(self, client):
        seed_portfolio()
        seed_config(staking_yield_pct=3, brackets=None)
        body = client.get("/api/forecast").json()
        assert body["warnings"] == ["ordinary_income_untaxed"]

    def test_a_missing_stored_yield_flags_staking_as_not_modelled(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["warnings"] == ["staking_income_not_modelled"]

    def test_a_staking_yield_query_clears_the_staking_warning(self, client):
        # The what-if slider models the income, so the run it describes
        # no longer leaves it out.
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast", params={"staking_yield_pct": 3}).json()
        assert body["warnings"] == []

    def test_a_configured_plan_carries_no_warnings(self, client):
        seed_portfolio()
        seed_config(staking_yield_pct=3)
        body = client.get("/api/forecast").json()
        assert body["warnings"] == []

    def test_a_california_year_without_state_brackets_flags_state_tax(self, client):
        seed_portfolio()
        seed_config(staking_yield_pct=3, state_treatment="CA_ordinary")
        body = client.get("/api/forecast").json()
        assert body["warnings"] == ["state_tax_not_modelled"]

    def test_a_state_with_no_income_tax_needs_no_schedule(self, client):
        seed_portfolio()
        seed_config(staking_yield_pct=3, state_treatment="NONE")
        body = client.get("/api/forecast").json()
        assert body["warnings"] == []


class TestStateTax:
    def test_a_california_year_lowers_the_age_100_balance(self, client):
        # Every simulated year grosses its draws up for the state too,
        # so the same portfolio ends lower than under a no-tax state.
        seed_portfolio()
        seed_config(staking_yield_pct=3, state_treatment="NONE")
        untaxed = client.get("/api/forecast").json()
        execute("DELETE FROM tax_param", ())
        insert_tax_param(
            state_treatment="CA_ordinary",
            state_brackets=STATE_BRACKETS_JSON,
            state_std_deduction=10_000,
        )
        taxed = client.get("/api/forecast").json()
        assert taxed["warnings"] == []
        assert taxed["balance_at_100"] < untaxed["balance_at_100"]


class TestPurchases:
    def test_a_purchase_dents_the_series_from_its_year(self, client):
        seed_portfolio()
        seed_config()
        base = client.get("/api/forecast").json()
        body = client.get("/api/forecast", params={"purchase": f"{year_at(45)}:100000"}).json()
        assert body["purchases"] == [
            {"year": year_at(45), "age": 45, "amount": 100_000.0, "ongoing_delta": 0.0}
        ]

        def total(point):
            return point["eth"] + point["brokerage"] + point["retirement"]

        # Balances record before the draw: identical through age 45...
        for index in range(45 - START_AGE + 1):
            assert body["series"][index] == base["series"][index]
        # ...then the lump (plus its tax and forgone growth) shows up.
        index_46 = 46 - START_AGE
        dent = total(base["series"][index_46]) - total(body["series"][index_46])
        assert dent >= 100_000

    def test_purchases_compose_as_repeated_params(self, client):
        seed_portfolio()
        seed_config()
        params = [
            ("purchase", f"{year_at(45)}:100000"),
            ("purchase", f"{year_at(50)}:70000:9000"),
        ]
        body = client.get("/api/forecast", params=params).json()
        assert [p["age"] for p in body["purchases"]] == [45, 50]
        assert body["purchases"][1]["ongoing_delta"] == 9_000.0

    def test_no_purchases_echo_as_empty_lists(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["purchases"] == []
        assert body["unaffordable"] == []

    def test_an_unaffordable_purchase_reports_year_age_and_short(self, client):
        # A 5,000,000 house at 45 can never leave the taxable buckets
        # pre-59½, but the base plan keeps clearing: the verdict stays
        # green while the year reports how far the lump missed.
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast", params={"purchase": f"{year_at(45)}:5000000"}).json()
        assert body["run_out_age"] is None
        (miss,) = body["unaffordable"]
        assert miss["year"] == year_at(45)
        assert miss["age"] == 45
        assert 3_000_000 < miss["short"] < 5_045_000

    def test_rejects_a_malformed_purchase(self, client):
        for bad in ("2036", "2036:", "2036:abc", "x:100000", "2036:1:2:3", ""):
            response = client.get("/api/forecast", params={"purchase": bad})
            assert response.status_code == 422, bad

    def test_rejects_a_purchase_in_the_past(self, client):
        params = {"purchase": f"{TODAY.year - 1}:100000"}
        assert client.get("/api/forecast", params=params).status_code == 422

    def test_rejects_a_purchase_beyond_age_100(self, client):
        params = {"purchase": f"{year_at(101)}:100000"}
        assert client.get("/api/forecast", params=params).status_code == 422

    def test_sensitivity_rows_simulate_with_the_purchases(self, client):
        seed_portfolio()
        seed_config()
        base_rows = client.get("/api/forecast").json()["sensitivity"]
        rows = client.get("/api/forecast", params={"purchase": f"{year_at(45)}:800000"}).json()[
            "sensitivity"
        ]
        # The levels stay whole percentages of net worth...
        assert [row["spend"] for row in rows] == [row["spend"] for row in base_rows]
        # ...but each outcome now carries the purchase, like every
        # other resolved override already does.
        by_spend = {row["spend"]: row for row in rows}
        base_by_spend = {row["spend"]: row for row in base_rows}
        assert by_spend[30_000.0]["balance_at_100"] < base_by_spend[30_000.0]["balance_at_100"]


class TestBands:
    def test_a_band_equals_its_purchase_delta_formulation(self, client):
        # A band is sugar over the engine's cumulative ongoing deltas:
        # stepping into 60,000 at 45 and back to the 45,000 baseline at
        # 55 is exactly a +15,000 delta and its -15,000 mirror, so the
        # simulations must agree to the float.
        seed_portfolio()
        seed_config()
        banded = client.get(
            "/api/forecast", params={"band": f"{year_at(45)}:{year_at(54)}:60000"}
        ).json()
        equivalent = client.get(
            "/api/forecast",
            params=[
                ("purchase", f"{year_at(45)}:0:15000"),
                ("purchase", f"{year_at(55)}:0:-15000"),
            ],
        ).json()
        assert banded["series"] == equivalent["series"]
        assert banded["run_out_age"] == equivalent["run_out_age"]
        assert banded["balance_at_100"] == equivalent["balance_at_100"]

    def test_bands_ride_outside_the_purchase_lists(self, client):
        # purchases[] and purchase_costs[] describe user-entered one-off
        # purchases; a compiled band shares their engine representation
        # but never their response surface.
        seed_portfolio()
        seed_config()
        body = client.get(
            "/api/forecast", params={"band": f"{year_at(45)}:{year_at(54)}:60000"}
        ).json()
        assert body["bands"] == [
            {"start_year": year_at(45), "end_year": year_at(54), "annual_amount": 60_000.0}
        ]
        assert body["purchases"] == []
        assert body["purchase_costs"] == []
        assert body["unaffordable"] == []

    def test_an_open_ended_band_never_steps_back_down(self, client):
        seed_portfolio()
        seed_config()
        banded = client.get("/api/forecast", params={"band": f"{year_at(70)}::30000"}).json()
        equivalent = client.get(
            "/api/forecast", params={"purchase": f"{year_at(70)}:0:-15000"}
        ).json()
        assert banded["series"] == equivalent["series"]
        assert banded["balance_at_100"] == equivalent["balance_at_100"]

    def test_a_band_covering_this_year_applies_from_the_start_age(self, client):
        # A schedule ages forward: a band that started five years ago
        # and still covers this year clamps to the simulation's first
        # year instead of erroring.
        seed_portfolio()
        seed_config()
        banded = client.get(
            "/api/forecast", params={"band": f"{TODAY.year - 5}:{year_at(45)}:60000"}
        ).json()
        equivalent = client.get(
            "/api/forecast",
            params=[
                ("purchase", f"{TODAY.year}:0:15000"),
                ("purchase", f"{year_at(46)}:0:-15000"),
            ],
        ).json()
        assert banded["series"] == equivalent["series"]

    def test_gaps_fall_back_to_the_resolved_spend(self, client):
        # Uncovered years spend the baseline — and the baseline is the
        # resolved spend, so ?spend= keeps meaning "the level outside
        # the bands".
        seed_portfolio()
        seed_config()
        banded = client.get(
            "/api/forecast",
            params={"spend": 50_000, "band": f"{year_at(50)}:{year_at(59)}:60000"},
        ).json()
        equivalent = client.get(
            "/api/forecast",
            params=[
                ("spend", "50000"),
                ("purchase", f"{year_at(50)}:0:10000"),
                ("purchase", f"{year_at(60)}:0:-10000"),
            ],
        ).json()
        assert banded["series"] == equivalent["series"]

    def test_bands_stay_in_the_baseline_and_the_cost_rows(self, client):
        # The baseline prices the purchases against the *banded* plan:
        # dropping the purchase must not also drop the schedule.
        seed_portfolio()
        seed_config()
        band = f"{year_at(45)}:{year_at(54)}:60000"
        flat = client.get("/api/forecast").json()
        band_only = client.get("/api/forecast", params={"band": band}).json()
        # The band really moves the plan — the equalities below must not
        # hold by everything collapsing to the flat run.
        assert band_only["balance_at_100"] != flat["balance_at_100"]
        body = client.get(
            "/api/forecast",
            params=[("band", band), ("purchase", f"{year_at(48)}:100000")],
        ).json()
        assert body["baseline"]["balance_at_100"] == band_only["balance_at_100"]
        assert body["baseline"]["run_out_age"] == band_only["run_out_age"]
        (cost,) = body["purchase_costs"]
        assert cost["balance_at_100"] == band_only["balance_at_100"]

    def test_rejects_a_malformed_band(self, client):
        for bad in (
            "2040",
            "2040:2050",
            "2040:2050:abc",
            "x:2050:60000",
            "2040:2050:60000:1",
            "2040:2050:-1",
        ):
            response = client.get("/api/forecast", params={"band": bad})
            assert response.status_code == 422, bad

    def test_rejects_overlapping_bands(self, client):
        response = client.get(
            "/api/forecast",
            params=[
                ("band", f"{year_at(45)}:{year_at(54)}:60000"),
                ("band", f"{year_at(50)}::30000"),
            ],
        )
        assert response.status_code == 422
        detail = response.json()["detail"]
        assert "overlap" in detail
        assert f"{year_at(45)}-{year_at(54)}" in detail
        assert f"{year_at(50)}+" in detail

    def test_rejects_a_band_entirely_in_the_past(self, client):
        params = {"band": f"{TODAY.year - 7}:{TODAY.year - 3}:60000"}
        assert client.get("/api/forecast", params=params).status_code == 422

    def test_rejects_a_band_beyond_age_100(self, client):
        params = {"band": f"{year_at(101)}::60000"}
        assert client.get("/api/forecast", params=params).status_code == 422


def save_bands(client, bands):
    response = client.post(
        "/api/spend-bands", json={"effective_date": TODAY.isoformat(), "bands": bands}
    )
    assert response.status_code == 201


class TestSavedSchedule:
    def test_a_saved_schedule_is_the_forecast_default(self, client):
        # The dashboard's Longevity card and every other bare caller
        # get the plan as saved — the band= param exists to override
        # it, not to opt in.
        seed_portfolio()
        seed_config()
        explicit = client.get(
            "/api/forecast", params={"band": f"{year_at(45)}:{year_at(54)}:60000"}
        ).json()
        save_bands(
            client,
            [{"start_year": year_at(45), "end_year": year_at(54), "annual_amount": 60_000}],
        )
        body = client.get("/api/forecast").json()
        assert body["series"] == explicit["series"]
        assert body["run_out_age"] == explicit["run_out_age"]
        assert body["bands"] == [
            {"start_year": year_at(45), "end_year": year_at(54), "annual_amount": 60_000.0}
        ]

    def test_a_lone_empty_band_overrides_back_to_flat(self, client):
        seed_portfolio()
        seed_config()
        flat = client.get("/api/forecast").json()
        assert flat["bands"] == []
        save_bands(
            client,
            [{"start_year": year_at(45), "end_year": year_at(54), "annual_amount": 60_000}],
        )
        body = client.get("/api/forecast", params={"band": ""}).json()
        assert body["series"] == flat["series"]
        assert body["bands"] == []

    def test_explicit_bands_replace_the_saved_schedule(self, client):
        seed_portfolio()
        seed_config()
        override = {"band": f"{year_at(70)}::30000"}
        unsaved = client.get("/api/forecast", params=override).json()
        save_bands(
            client,
            [{"start_year": year_at(45), "end_year": year_at(54), "annual_amount": 60_000}],
        )
        body = client.get("/api/forecast", params=override).json()
        assert body["series"] == unsaved["series"]
        assert body["bands"] == [
            {"start_year": year_at(70), "end_year": None, "annual_amount": 30_000.0}
        ]

    def test_an_aged_out_saved_band_is_skipped(self, client):
        # A schedule saved years ago may hold bands entirely behind us
        # now. They are history, not errors — the saved path never
        # re-validates, it just compiles nothing for them.
        seed_portfolio()
        seed_config()
        flat = client.get("/api/forecast").json()
        version = execute(
            "INSERT INTO spend_band_version (effective_date) VALUES (?)",
            ((TODAY.replace(year=TODAY.year - 6)).isoformat(),),
        )
        execute(
            "INSERT INTO spend_band (version_id, start_year, end_year, annual_amount)"
            " VALUES (?, ?, ?, ?)",
            (version, TODAY.year - 5, TODAY.year - 1, 60_000),
        )
        body = client.get("/api/forecast").json()
        assert body["series"] == flat["series"]
        assert body["run_out_age"] == flat["run_out_age"]

    def test_a_spend_override_scales_a_gapless_saved_schedule(self, client):
        # ?spend= alone means "live at this overall level", the
        # sensitivity table's own reading: the saved schedule scales by
        # spend over the plan's target — 90,000 is 2x the 45,000
        # target, so the 60,000 band doubles — or a schedule covering
        # every year would swallow the override whole. The echoed bands
        # are the ones simulated.
        seed_portfolio()
        seed_config()
        save_bands(client, [{"start_year": TODAY.year, "annual_amount": 60_000}])
        explicit = client.get(
            "/api/forecast", params={"spend": 90_000, "band": f"{TODAY.year}::120000"}
        ).json()
        body = client.get("/api/forecast", params={"spend": 90_000}).json()
        assert body["series"] == explicit["series"]
        assert body["run_out_age"] == explicit["run_out_age"]
        assert body["balance_at_100"] == explicit["balance_at_100"]
        assert body["bands"] == [
            {"start_year": TODAY.year, "end_year": None, "annual_amount": 120_000.0}
        ]

    def test_a_spend_override_scales_a_gapped_saved_schedule(self, client):
        # With gaps the whole plan still moves together: the uncovered
        # years sit at the override and the band scales beside them.
        seed_portfolio()
        seed_config()
        save_bands(
            client,
            [{"start_year": year_at(45), "end_year": year_at(54), "annual_amount": 60_000}],
        )
        explicit = client.get(
            "/api/forecast",
            params={"spend": 90_000, "band": f"{year_at(45)}:{year_at(54)}:120000"},
        ).json()
        body = client.get("/api/forecast", params={"spend": 90_000}).json()
        assert body["series"] == explicit["series"]
        assert body["bands"] == explicit["bands"]


class TestBandedSensitivity:
    def test_levels_scale_the_whole_schedule(self, client):
        # The sensitivity axis means "what if we lived at this overall
        # level" — with a schedule, that scales every band along with
        # the baseline, or a fully-banded plan would make the table
        # inert. The seeded 1.5M portfolio puts 90,000 on the axis:
        # exactly 2x the 45,000 target, so the 60,000 band doubles.
        seed_portfolio()
        seed_config()
        rows = client.get(
            "/api/forecast", params={"band": f"{year_at(45)}:{year_at(54)}:60000"}
        ).json()["sensitivity"]
        (row,) = [row for row in rows if row["spend"] == 90_000.0]
        direct = client.get(
            "/api/forecast",
            params={"spend": 90_000, "band": f"{year_at(45)}:{year_at(54)}:120000"},
        ).json()
        assert row["run_out_age"] == direct["run_out_age"]
        assert row["balance_at_100"] == direct["balance_at_100"]


class TestBaseline:
    def test_the_baseline_is_the_no_purchase_outcome(self, client):
        # One call answers both "where do I land?" and "what did the
        # purchases cost me?" — the baseline matches a purchase-free
        # request, series included, so the chart can draw the
        # divergence.
        seed_portfolio()
        seed_config()
        base = client.get("/api/forecast").json()
        body = client.get("/api/forecast", params={"purchase": f"{year_at(45)}:800000"}).json()
        assert body["baseline"]["run_out_age"] == base["run_out_age"]
        assert body["baseline"]["balance_at_100"] == pytest.approx(base["balance_at_100"])
        assert body["baseline"]["series"] == base["series"]
        assert body["balance_at_100"] < base["balance_at_100"]

    def test_without_purchases_the_baseline_equals_the_headline(self, client):
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert body["baseline"]["run_out_age"] == body["run_out_age"]
        assert body["baseline"]["balance_at_100"] == pytest.approx(body["balance_at_100"])
        assert body["baseline"]["series"] == body["series"]

    def test_each_purchase_reports_the_outcome_without_it(self, client):
        # One row per purchase, dropping just that one: the house row's
        # outcome carries the car and vice versa — the marginal cost of
        # each, not the total.
        seed_portfolio()
        seed_config()
        house = f"{year_at(45)}:400000"
        car = f"{year_at(50)}:80000"
        body = client.get("/api/forecast", params=[("purchase", house), ("purchase", car)]).json()
        car_only = client.get("/api/forecast", params={"purchase": car}).json()
        house_only = client.get("/api/forecast", params={"purchase": house}).json()

        costs = body["purchase_costs"]
        assert [(row["year"], row["amount"]) for row in costs] == [
            (year_at(45), 400_000.0),
            (year_at(50), 80_000.0),
        ]
        assert costs[0]["balance_at_100"] == pytest.approx(car_only["balance_at_100"])
        assert costs[0]["run_out_age"] == car_only["run_out_age"]
        assert costs[1]["balance_at_100"] == pytest.approx(house_only["balance_at_100"])

    def test_no_purchases_means_no_cost_rows(self, client):
        seed_portfolio()
        seed_config()
        assert client.get("/api/forecast").json()["purchase_costs"] == []


class TestSensitivity:
    def test_levels_are_whole_percentages_of_net_worth(self, client):
        # 1.5M of balances → 2% through 6%, the 4% middle the classic
        # withdrawal rule of thumb.
        seed_portfolio()
        seed_config()
        body = client.get("/api/forecast").json()
        assert [row["spend"] for row in body["sensitivity"]] == [
            30_000.0,
            45_000.0,
            60_000.0,
            75_000.0,
            90_000.0,
        ]

    def test_levels_round_to_the_nearest_thousand(self, client):
        # 1,512,345 of net worth: 4% = 60,493.80 → 60,000, 5% =
        # 75,617.25 → 76,000.
        seed_portfolio(eth_balance=412_345)
        seed_config()
        body = client.get("/api/forecast").json()
        assert [row["spend"] for row in body["sensitivity"]] == [
            30_000.0,
            45_000.0,
            60_000.0,
            76_000.0,
            91_000.0,
        ]

    def test_each_row_carries_its_own_outcome(self, client):
        seed_portfolio()
        seed_config()
        rows = client.get("/api/forecast").json()["sensitivity"]
        by_spend = {row["spend"]: row for row in rows}
        assert by_spend[30_000.0]["run_out_age"] is None
        assert by_spend[30_000.0]["balance_at_100"] > 0
        assert by_spend[90_000.0]["run_out_age"] is not None


class TestSeriesByTier:
    """The chart has one band per withdrawal tier, so a tier that splits
    into two buckets still reports one balance — and the HSA tier gets a
    band of its own."""

    def test_the_hsa_tier_is_its_own_band(self, client):
        seed_portfolio()
        hsa = insert_account(
            "Fidelity HSA", "hsa", tax_treatment="TAX_FREE", priority=4, access_age=65
        )
        insert_balance(hsa, 200_000)
        seed_config()
        first = client.get("/api/forecast").json()["series"][0]
        assert first["hsa"] == pytest.approx(200_000)
        assert first["retirement"] == pytest.approx(500_000)

    def test_two_owners_401k_buckets_report_one_balance(self, client):
        eth = insert_account("Ethereum", "eth", priority=1)
        insert_balance(eth, 400_000, cost_basis=4_000)
        for owner in ("you", "spouse"):
            account = insert_account(
                f"{owner} 401(k)",
                "401k",
                tax_treatment="ORDINARY",
                priority=3,
                access_age=59.5,
                owner=owner,
            )
            insert_balance(account, 250_000)
        seed_config()
        first = client.get("/api/forecast").json()["series"][0]
        assert first["retirement"] == pytest.approx(500_000)

    def test_a_portfolio_without_an_hsa_reports_a_zero_band(self, client):
        seed_portfolio()
        seed_config()
        assert client.get("/api/forecast").json()["series"][0]["hsa"] == 0.0


class TestFirstUnlockAge:
    """The bridge card counts the years until the first locked bucket
    opens, measured on your own age axis — a younger owner's gate lands
    later there than the age she will actually be."""

    def test_it_is_the_earliest_gate_on_your_age_axis(self, client):
        seed_portfolio()
        seed_config()
        assert client.get("/api/forecast").json()["first_unlock_age"] == 59.5

    def test_a_spouse_only_gate_lands_three_years_out(self, client):
        eth = insert_account("Ethereum", "eth", priority=1)
        insert_balance(eth, 400_000, cost_basis=4_000)
        hers = insert_account(
            "Her 401(k)",
            "401k",
            tax_treatment="ORDINARY",
            priority=3,
            access_age=59.5,
            owner="spouse",
        )
        insert_balance(hers, 500_000)
        seed_config()
        assert client.get("/api/forecast").json()["first_unlock_age"] == 62.5

    def test_it_is_null_when_no_bucket_is_gated(self, client):
        eth = insert_account("Ethereum", "eth", priority=1)
        insert_balance(eth, 400_000, cost_basis=4_000)
        seed_config()
        assert client.get("/api/forecast").json()["first_unlock_age"] is None


# A made-up mortgage: $2,000 a month at a zero rate, so the schedule is
# plain division, sized to end on a $500 stub in June ten years out.
PAYMENT = 2_000
PAYOFF_YEAR = TODAY.year + 10
PAYOFF_MONTH = 6
PAYOFF_YEAR_PAYMENTS = 5 * PAYMENT + 500


def seed_mortgage(*, balance="schedule", terms=True):
    """A liability account, its ledger balance dated today, and the
    terms. The default balance leaves exactly enough payments to end in
    June of PAYOFF_YEAR; balance=None enters no balance row at all."""
    account = execute(
        "INSERT INTO account (name, kind, tax_treatment, is_liability, is_investable)"
        " VALUES ('Mortgage', 'mortgage', 'NONE', 1, 0)",
        (),
    )
    if balance == "schedule":
        months = 10 * 12 + PAYOFF_MONTH - TODAY.month
        balance = (months - 1) * PAYMENT + 500
    if balance is not None:
        insert_balance(account, balance)
    if terms:
        execute(
            "INSERT INTO mortgage (effective_date, account_id, annual_rate, monthly_pi,"
            " monthly_extra, monthly_escrow) VALUES (?, ?, 0, 1500, 500, 400)",
            (TODAY.isoformat(), account),
        )
    return account


def seed_flat_plan(annual_target=60_000, balance=10_000_000):
    """One untaxed, ungated bucket and a return equal to inflation: the
    real rate is zero and no draw owes tax, so the fall in the balance
    from one January to the next is exactly what that year was
    charged."""
    account = insert_account("Tax-free", "hsa", tax_treatment="TAX_FREE", priority=4)
    insert_balance(account, balance)
    insert_spend_plan(annual_target=annual_target)
    insert_assumption(return_pct=3, inflation_pct=3)
    insert_tax_param()


def charged(body, years_out):
    """What the simulation drew in the year years_out from now."""

    def total(point):
        return point["eth"] + point["brokerage"] + point["retirement"] + point["hsa"]

    series = body["series"]
    return total(series[years_out]) - total(series[years_out + 1])


class TestMortgage:
    """The mortgage's P&I and extra principal are a fixed nominal
    payment: the forecast runs in today's dollars, so the payment's
    share of a spend level erodes with inflation every year and stops
    at the payoff, while everything else stays flat. Escrow is not part
    of it. Figures are made up."""

    def test_the_first_year_is_charged_the_full_level(self, client):
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast").json()
        assert charged(body, 0) == pytest.approx(60_000)

    def test_a_later_year_is_charged_the_eroded_payment(self, client):
        # $36,000 of everything else, plus twelve $2,000 payments
        # deflated by the years elapsed.
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast").json()
        assert charged(body, 1) == pytest.approx(36_000 + 24_000 / 1.03)
        assert charged(body, 5) == pytest.approx(36_000 + 24_000 / 1.03**5)

    def test_the_payoff_year_is_charged_only_the_payments_still_due(self, client):
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast").json()
        assert charged(body, 10) == pytest.approx(36_000 + PAYOFF_YEAR_PAYMENTS / 1.03**10)

    def test_the_target_drops_by_the_payment_after_the_payoff(self, client):
        # No band covers these years, so they fall back to the target,
        # which contains a payment that has ended.
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast").json()
        assert charged(body, 11) == pytest.approx(36_000)
        assert charged(body, 30) == pytest.approx(36_000)

    def test_escrow_is_not_part_of_the_payment(self, client):
        # The terms carry $400 of escrow; only P&I plus extra erodes.
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast").json()
        assert body["mortgage_adjustment"]["monthly_payment"] == 2_000.0

    def test_a_band_starting_before_the_payoff_contains_the_payment(self, client):
        # The band was written while the mortgage was running, so its
        # amount holds the payment — through the erosion and past the
        # payoff alike.
        seed_flat_plan()
        seed_mortgage()
        save_bands(
            client,
            [
                {
                    "start_year": TODAY.year + 2,
                    "end_year": TODAY.year + 14,
                    "annual_amount": 70_000,
                }
            ],
        )
        body = client.get("/api/forecast").json()
        assert charged(body, 5) == pytest.approx(46_000 + 24_000 / 1.03**5)
        assert charged(body, 12) == pytest.approx(46_000)

    def test_a_band_starting_in_the_payoff_year_is_charged_as_entered(self, client):
        # A band that begins once the mortgage is ending was written
        # with it gone: taking the payment out again would count the
        # payoff twice.
        seed_flat_plan()
        seed_mortgage()
        save_bands(
            client,
            [{"start_year": PAYOFF_YEAR, "end_year": None, "annual_amount": 50_000}],
        )
        body = client.get("/api/forecast").json()
        assert charged(body, 10) == pytest.approx(50_000)
        assert charged(body, 12) == pytest.approx(50_000)

    def test_a_band_starting_after_the_payoff_is_charged_as_entered(self, client):
        seed_flat_plan()
        seed_mortgage()
        save_bands(
            client,
            [{"start_year": PAYOFF_YEAR + 3, "end_year": None, "annual_amount": 50_000}],
        )
        body = client.get("/api/forecast").json()
        assert charged(body, 12) == pytest.approx(36_000)
        assert charged(body, 13) == pytest.approx(50_000)

    def test_a_what_if_band_follows_the_same_rule(self, client):
        seed_flat_plan()
        seed_mortgage()
        params = [
            ("band", f"{TODAY.year + 2}:{TODAY.year + 6}:70000"),
            ("band", f"{PAYOFF_YEAR}::50000"),
        ]
        body = client.get("/api/forecast", params=params).json()
        assert charged(body, 5) == pytest.approx(46_000 + 24_000 / 1.03**5)
        assert charged(body, 12) == pytest.approx(50_000)

    def test_the_response_says_the_adjustment_is_applied(self, client):
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast").json()
        assert body["mortgage_adjustment"] == {
            "monthly_payment": 2_000.0,
            "payoff_date": f"{PAYOFF_YEAR}-{PAYOFF_MONTH:02d}-01",
            "inflation_pct": 3.0,
        }

    def test_a_what_if_inflation_drives_the_erosion(self, client):
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast", params={"return_pct": 5, "inflation_pct": 5}).json()
        assert charged(body, 5) == pytest.approx(36_000 + 24_000 / 1.05**5)
        assert body["mortgage_adjustment"]["inflation_pct"] == 5.0

    def test_a_what_if_spend_scales_the_rest_not_the_payment(self, client):
        # Living at $90,000 overall is $66,000 of everything else: the
        # payment is fixed by the loan, not by the lifestyle.
        seed_flat_plan()
        seed_mortgage()
        body = client.get("/api/forecast", params={"spend": 90_000}).json()
        assert charged(body, 0) == pytest.approx(90_000)
        assert charged(body, 5) == pytest.approx(66_000 + 24_000 / 1.03**5)
        assert charged(body, 11) == pytest.approx(66_000)

    def test_a_level_below_the_payment_never_charges_a_negative_rest(self, client):
        # Net worth of $1,000,000 less the loan puts the 2% sensitivity
        # level under the $24,000 payment. That row can owe the eroding
        # payments and nothing else — never a credit for the difference.
        seed_flat_plan(balance=1_000_000)
        seed_mortgage()
        body = client.get("/api/forecast").json()
        lowest = body["sensitivity"][0]
        assert lowest["spend"] < 24_000
        payments = sum(24_000 / 1.03**n for n in range(10)) + PAYOFF_YEAR_PAYMENTS / 1.03**10
        assert lowest["balance_at_100"] == pytest.approx(1_000_000 - payments)

    def test_no_mortgage_terms_leave_the_forecast_as_it_was(self, client):
        seed_flat_plan()
        seed_mortgage(terms=False)
        body = client.get("/api/forecast").json()
        assert body["mortgage_adjustment"] is None
        assert charged(body, 5) == pytest.approx(60_000)
        assert charged(body, 30) == pytest.approx(60_000)

    def test_terms_without_a_balance_leave_the_forecast_as_it_was(self, client):
        # No balance, no schedule: there is no payoff to end the
        # payment at.
        seed_flat_plan()
        seed_mortgage(balance=None)
        body = client.get("/api/forecast").json()
        assert body["mortgage_adjustment"] is None
        assert charged(body, 5) == pytest.approx(60_000)

    def test_a_paid_off_loan_leaves_the_forecast_as_it_was(self, client):
        # Once the balance is zero the levels are read as entered: the
        # plan is expected to have dropped the payment by then.
        seed_flat_plan()
        seed_mortgage(balance=0)
        body = client.get("/api/forecast").json()
        assert body["mortgage_adjustment"] is None
        assert charged(body, 5) == pytest.approx(60_000)
