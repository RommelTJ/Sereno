"""The mortgage amortization engine: balance, rate, and payment solved to
a month count and the interest paid getting there. The final month is a
partial payment, never an overshoot, and a payment that cannot cover one
month's interest never amortizes at all — it returns None rather than
looping forever. Escrow is deliberately absent: property tax and
insurance ride along with the payment but pay down no principal.

The same payment priced for the planners: fixed in nominal dollars, so
worth less in today's dollars every year, and gone after the payoff
month. All figures here are made up.
"""

import pytest

from sereno.engine.mortgage import FixedPayment, amortize, real_annual_payment, split_spend

# $2,000 a month, the last payment a $500 stub landing in June 2046.
PAYMENT = FixedPayment(monthly=2_000, final=500, payoff_year=2046, payoff_month=6)


def real(year, payment=PAYMENT, base_year=2026, inflation_pct=3.0):
    return real_annual_payment(payment, year=year, base_year=base_year, inflation_pct=inflation_pct)


def solve(balance=1000.0, annual_rate=0.12, monthly_payment=500.0):
    return amortize(
        balance=balance,
        annual_rate=annual_rate,
        monthly_payment=monthly_payment,
    )


class TestSchedule:
    def test_solves_a_hand_checkable_schedule(self):
        # $1,000 at 12% (1%/mo), paying $500: interest 10.00 on a $1,000
        # balance, then 5.10 on 510.00, then 0.151 on the 15.10 stub.
        schedule = solve()
        assert schedule.months == 3
        assert schedule.total_interest == pytest.approx(15.251)

    def test_counts_the_final_partial_month(self):
        # The third month owes $15.25, not another $500 — a schedule that
        # dropped the stub would report two months and understate the term.
        assert solve().months == 3

    def test_a_zero_rate_is_the_balance_over_the_payment(self):
        schedule = solve(balance=12000, annual_rate=0.0, monthly_payment=1000)
        assert schedule.months == 12
        assert schedule.total_interest == 0.0

    def test_a_payment_larger_than_the_balance_takes_one_month(self):
        schedule = solve(monthly_payment=5000)
        assert schedule.months == 1
        assert schedule.total_interest == pytest.approx(10.0)

    def test_a_paid_off_balance_has_nothing_left_to_run(self):
        schedule = solve(balance=0.0)
        assert schedule.months == 0
        assert schedule.total_interest == 0.0

    def test_solves_a_full_length_mortgage(self):
        # $150,000 at 3% paying $1,075: the closed form puts the term at
        # 171.81 months, so the schedule runs 172 with the last one partial.
        schedule = solve(balance=150000, annual_rate=0.03, monthly_payment=1075)
        assert schedule.months == 172
        assert schedule.total_interest == pytest.approx(34698.80, abs=0.01)


class TestFinalPayment:
    """The last month owes whatever is left, not another full payment —
    the figure a calendar of payments needs for the month the loan ends."""

    def test_the_last_month_owes_the_stub(self):
        # The hand-checkable schedule's third month: 15.10 of balance
        # plus 0.151 of interest.
        assert solve().final_payment == pytest.approx(15.251)

    def test_the_payments_sum_to_the_balance_plus_the_interest(self):
        schedule = solve(balance=150000, annual_rate=0.03, monthly_payment=1075)
        paid = (schedule.months - 1) * 1075 + schedule.final_payment
        assert paid == pytest.approx(150000 + schedule.total_interest)

    def test_an_exact_schedule_ends_on_a_full_payment(self):
        schedule = solve(balance=12000, annual_rate=0.0, monthly_payment=1000)
        assert schedule.final_payment == pytest.approx(1000)

    def test_a_paid_off_balance_owes_no_final_payment(self):
        assert solve(balance=0.0).final_payment == 0.0


class TestExtraPrincipal:
    def test_a_bigger_payment_shortens_the_term(self):
        assert solve(monthly_payment=1000).months < solve(monthly_payment=500).months

    def test_a_bigger_payment_costs_less_interest(self):
        assert (
            solve(balance=150000, annual_rate=0.03, monthly_payment=1275).total_interest
            < solve(balance=150000, annual_rate=0.03, monthly_payment=1075).total_interest
        )

    def test_extra_principal_on_a_full_length_mortgage(self):
        # $200/mo on top of $1,075 P&I: 172 months becomes 140.
        schedule = solve(balance=150000, annual_rate=0.03, monthly_payment=1275)
        assert schedule.months == 140
        assert schedule.total_interest == pytest.approx(27858.77, abs=0.01)


class TestPaymentsThatNeverAmortize:
    def test_a_payment_equal_to_the_interest_never_pays_off(self):
        # $1,000 at 12% owes exactly $10 of interest a month.
        assert solve(monthly_payment=10) is None

    def test_a_payment_below_the_interest_never_pays_off(self):
        assert solve(monthly_payment=9.99) is None

    def test_a_zero_payment_never_pays_off(self):
        assert solve(annual_rate=0.0, monthly_payment=0) is None


class TestRealAnnualPayment:
    """A year of the payment in the base year's dollars: the nominal
    amount never moves, so inflation shrinks it a little more each
    year until the payoff ends it."""

    def test_the_base_year_costs_twelve_full_payments(self):
        assert real(2026) == pytest.approx(24_000)

    def test_a_later_year_is_deflated_by_the_years_elapsed(self):
        assert real(2027) == pytest.approx(24_000 / 1.03)
        assert real(2036) == pytest.approx(24_000 / 1.03**10)

    def test_twenty_years_on_the_payment_is_worth_about_eleven_hundred(self):
        # The issue's example: $2,000 a month at 3% is about $1,107 a
        # month in today's dollars twenty years on.
        late = FixedPayment(monthly=2_000, final=2_000, payoff_year=2050, payoff_month=12)
        assert real(2046, payment=late) / 12 == pytest.approx(1_107.35, abs=0.01)

    def test_the_payoff_year_charges_the_months_paid_and_the_stub(self):
        # January to May in full, then June's $500 stub.
        assert real(2046) == pytest.approx((5 * 2_000 + 500) / 1.03**20)

    def test_a_year_after_the_payoff_costs_nothing(self):
        assert real(2047) == 0.0
        assert real(2080) == 0.0

    def test_zero_inflation_leaves_only_the_payoff(self):
        assert real(2040, inflation_pct=0.0) == pytest.approx(24_000)
        assert real(2046, inflation_pct=0.0) == pytest.approx(10_500)
        assert real(2047, inflation_pct=0.0) == 0.0

    def test_a_higher_inflation_assumption_erodes_the_payment_faster(self):
        assert real(2036, inflation_pct=5.0) < real(2036, inflation_pct=3.0)

    def test_a_payoff_in_the_base_year_is_not_deflated(self):
        soon = FixedPayment(monthly=2_000, final=500, payoff_year=2026, payoff_month=3)
        assert real(2026, payment=soon) == pytest.approx(4_500)


def split(level, year, payment=PAYMENT, base_year=2026, inflation_pct=3.0):
    return split_spend(level, payment, year=year, base_year=base_year, inflation_pct=inflation_pct)


class TestSplitSpend:
    """A spend level that contains the payment, priced for one year:
    everything else stays in today's dollars, and the payment's share
    is swapped for what it really costs that year."""

    def test_the_base_year_costs_the_level_unchanged(self):
        assert split(60_000, 2026) == pytest.approx(60_000)

    def test_a_later_year_is_the_rest_plus_the_eroded_payment(self):
        # $36,000 of everything else, plus $24,000 deflated ten years.
        assert split(60_000, 2036) == pytest.approx(36_000 + 24_000 / 1.03**10)

    def test_the_payoff_year_keeps_only_the_payments_still_due(self):
        assert split(60_000, 2046) == pytest.approx(36_000 + 10_500 / 1.03**20)

    def test_after_the_payoff_the_level_drops_by_the_whole_payment(self):
        assert split(60_000, 2047) == pytest.approx(36_000)

    def test_the_rest_is_never_deflated(self):
        # Only the fixed share erodes: at a level that is all payment,
        # nothing is left over to hold flat.
        assert split(24_000, 2036) == pytest.approx(24_000 / 1.03**10)

    def test_a_level_below_the_payment_floors_the_rest_at_zero(self):
        # A what-if level smaller than the payment cannot make the rest
        # of the spending negative.
        assert split(20_000, 2036) == pytest.approx(24_000 / 1.03**10)
        assert split(20_000, 2047) == 0.0
