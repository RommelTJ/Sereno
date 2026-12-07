"""The bridge guardrail engine: do the assets reachable today cover the
spending still due before the first locked account opens? The need is
that spending summed at zero real growth, year by year; the zone comes
from accessible ÷ need against configured coverage thresholds.
"""

from datetime import date

import pytest

from sereno.engine.guardrails import bridge_need


def flat(amount):
    return lambda year: amount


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
