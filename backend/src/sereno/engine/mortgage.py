"""Mortgage amortization: a balance, a rate, and a monthly payment solved
to a month count, the interest paid getting there, and the stub the last
month owes. Pure math over the
caller's numbers — fetching the balance from the ledger and the terms from
config is the API layer's job.

Escrow never appears here. Property tax and insurance ride along with the
payment but pay down no principal, so folding them in would shorten the
schedule that the payoff date depends on.

The planners run in today's dollars, and a fixed payment is not in
them: its nominal amount never moves, so its real cost falls every year
with inflation and stops at the payoff. real_annual_payment prices one
calendar year of it that way, and split_spend applies that to a spend
level that contains the payment — only the fixed share erodes, the rest
stays in today's dollars.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Amortization:
    months: int
    total_interest: float
    # What the last month owes: the stub, not another full payment. Zero
    # when there is nothing left to pay.
    final_payment: float


def amortize(
    *,
    balance: float,
    annual_rate: float,
    monthly_payment: float,
) -> Amortization | None:
    """Months to payoff and total interest, or None when the payment never
    amortizes — a payment at or below one month's interest leaves the
    balance flat or growing, so there is no payoff date to report."""
    monthly_rate = annual_rate / 12
    months = 0
    total_interest = 0.0
    payment = 0.0
    while balance > 0:
        interest = balance * monthly_rate
        if monthly_payment <= interest:
            return None
        # The last month owes the stub, not another full payment.
        payment = min(monthly_payment, balance + interest)
        total_interest += interest
        balance = balance + interest - payment
        months += 1
    return Amortization(months=months, total_interest=total_interest, final_payment=payment)


@dataclass(frozen=True)
class FixedPayment:
    """A fixed nominal payment on the calendar: monthly every month
    through the payoff month, whose own payment is the final stub."""

    monthly: float
    final: float
    payoff_year: int
    payoff_month: int


def real_annual_payment(
    payment: FixedPayment,
    *,
    year: int,
    base_year: int,
    inflation_pct: float,
) -> float:
    """One calendar year of the payment in base_year's dollars. Every
    year before the payoff year owes twelve full payments, the payoff
    year owes its months up to the payoff plus the stub, and later
    years owe nothing. The nominal total is then deflated by the whole
    years elapsed since base_year — the planners' annual grain, so the
    base year itself is never deflated."""
    if year > payment.payoff_year:
        return 0.0
    if year < payment.payoff_year:
        nominal = 12 * payment.monthly
    else:
        nominal = (payment.payoff_month - 1) * payment.monthly + payment.final
    return nominal / (1 + inflation_pct / 100) ** max(0, year - base_year)


def split_spend(
    level: float,
    payment: FixedPayment,
    *,
    year: int,
    base_year: int,
    inflation_pct: float,
) -> float:
    """What a spend level that contains the payment costs in one year,
    in base_year's dollars. The level holds twelve payments at today's
    value; those come out and the year's real cost goes in, so the rest
    of the spending is untouched. A level smaller than the payment —
    a low what-if — floors the rest at zero instead of going negative."""
    rest = max(0.0, level - 12 * payment.monthly)
    return rest + real_annual_payment(
        payment, year=year, base_year=base_year, inflation_pct=inflation_pct
    )
