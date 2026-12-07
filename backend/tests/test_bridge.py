"""The bridge guardrail engine: do the assets reachable today cover the
spending still due before the first locked account opens? The need is
that spending summed at zero real growth, year by year; the zone comes
from accessible ÷ need against configured coverage thresholds.
"""

from datetime import date

import pytest

from sereno.engine.guardrails import binding_guardrail, bridge_need, evaluate_bridge


def flat(amount):
    return lambda year: amount


def decide(
    accessible=1_000_000, need=1_000_000, floor_need=600_000, raise_coverage=1.5, cut_coverage=1.0
):
    return evaluate_bridge(
        accessible=accessible,
        need=need,
        floor_need=floor_need,
        raise_coverage=raise_coverage,
        cut_coverage=cut_coverage,
    )


class TestBridgeNeed:
    def test_sums_every_year_before_the_unlock(self):
        # January: 2026, 2027 and 2028 in full; 2029 is the unlock year.
        need = bridge_need(today=date(2026, 1, 15), unlock_year=2029, amount_for=flat(60_000))
        assert need == pytest.approx(180_000)

    def test_the_unlock_year_itself_is_not_charged(self):
        need = bridge_need(today=date(2026, 1, 1), unlock_year=2027, amount_for=flat(60_000))
        assert need == pytest.approx(60_000)

    def test_the_current_year_counts_only_its_months_not_yet_complete(self):
        # October: the in-progress month counts whole, so three of
        # twelve months of 2026 remain, then 2027 in full.
        need = bridge_need(today=date(2026, 10, 20), unlock_year=2028, amount_for=flat(60_000))
        assert need == pytest.approx(15_000 + 60_000)

    def test_december_leaves_one_month_of_the_current_year(self):
        need = bridge_need(today=date(2026, 12, 31), unlock_year=2027, amount_for=flat(60_000))
        assert need == pytest.approx(5_000)

    def test_each_year_takes_its_own_amount(self):
        # A scheduled step — health premiums after employer cover ends —
        # is counted from the year it starts, not once it has been paid.
        amounts = {2026: 60_000, 2027: 60_000, 2028: 72_000}
        need = bridge_need(today=date(2026, 7, 1), unlock_year=2029, amount_for=amounts.__getitem__)
        assert need == pytest.approx(30_000 + 60_000 + 72_000)

    def test_nothing_is_due_once_the_unlock_year_has_arrived(self):
        need = bridge_need(today=date(2029, 3, 1), unlock_year=2029, amount_for=flat(60_000))
        assert need == 0


class TestBridgeCoverage:
    def test_coverage_is_accessible_over_need(self):
        assert decide(accessible=900_000, need=1_200_000).coverage == pytest.approx(0.75)

    def test_floor_coverage_is_accessible_over_the_floor_need(self):
        decision = decide(accessible=900_000, floor_need=600_000)
        assert decision.floor_coverage == pytest.approx(1.5)

    def test_no_floor_means_no_floor_coverage(self):
        decision = decide(floor_need=None)
        assert decision.floor_coverage is None
        assert decision.floor_trigger is None


class TestBridgeZones:
    def test_holds_between_the_thresholds(self):
        assert decide(accessible=1_200_000).zone == "hold"

    def test_cuts_below_the_cut_threshold(self):
        assert decide(accessible=990_000).zone == "cut"

    def test_raises_above_the_raise_threshold(self):
        assert decide(accessible=1_510_000).zone == "raise"

    def test_coverage_exactly_on_a_threshold_holds(self):
        # Strict comparisons, like the rate guardrail's rails.
        assert decide(accessible=1_000_000).zone == "hold"
        assert decide(accessible=1_500_000).zone == "hold"

    def test_the_thresholds_come_from_config_not_constants(self):
        assert decide(accessible=950_000, cut_coverage=0.9).zone == "hold"
        assert decide(accessible=1_250_000, raise_coverage=1.2).zone == "raise"

    def test_floor_short_when_even_the_floor_is_not_covered(self):
        # Below the floor need a spending cut no longer fixes the
        # bridge — the plan-level zone would only say cut.
        assert decide(accessible=590_000).zone == "floor_short"

    def test_floor_short_outranks_cut(self):
        assert decide(accessible=590_000, cut_coverage=0.5).zone == "floor_short"

    def test_exactly_covering_the_floor_is_not_floor_short(self):
        assert decide(accessible=600_000).zone == "cut"

    def test_without_a_floor_the_zone_never_reads_floor_short(self):
        assert decide(accessible=1, floor_need=None).zone == "cut"


class TestBridgeTriggers:
    """The accessible-asset levels where each zone flips, for the need
    as it stands today: the need falls every year as the unlock
    approaches, so these are never permanent safe levels."""

    def test_the_cut_trigger_is_the_cut_threshold_times_the_need(self):
        assert decide(need=1_200_000, cut_coverage=0.9).cut_trigger == pytest.approx(1_080_000)

    def test_the_raise_trigger_is_the_raise_threshold_times_the_need(self):
        assert decide(need=1_200_000).raise_trigger == pytest.approx(1_800_000)

    def test_the_floor_trigger_is_the_floor_need(self):
        assert decide(floor_need=600_000).floor_trigger == 600_000


class TestBindingGuardrail:
    """Two guardrails, one decision: the binding one is whichever reads
    stricter — floor_short over cut over hold over raise. Agreement
    binds neither."""

    def test_a_stricter_bridge_binds(self):
        assert binding_guardrail("hold", "cut") == "bridge"

    def test_a_stricter_rate_binds(self):
        assert binding_guardrail("cut", "hold") == "rate"

    def test_a_hold_binds_over_a_raise(self):
        # Room to raise on one measure is not room to raise.
        assert binding_guardrail("raise", "hold") == "bridge"
        assert binding_guardrail("hold", "raise") == "rate"

    def test_floor_short_binds_over_a_cut(self):
        assert binding_guardrail("cut", "floor_short") == "bridge"

    @pytest.mark.parametrize("zone", ["cut", "hold", "raise"])
    def test_agreement_binds_neither(self, zone):
        assert binding_guardrail(zone, zone) is None

    def test_no_bridge_binds_nothing(self):
        assert binding_guardrail("cut", None) is None
