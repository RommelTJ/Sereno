"""Guyton-Klinger guardrails: the ±band around the stored at-retirement
rate is the trigger, the ~10% spending adjustment is the response — never
a reset back to the band. Ported from the design handoff's guardrail
rules. Pure math over the caller's numbers; fetching balances and config
is the API layer's job, which also guards investable > 0.

The bridge guardrail sits beside it and asks the earlier question for
an early retiree: do the assets reachable today cover the spending due
before the first locked account opens? The rate above cannot see that —
its denominator counts locked money — so the bridge compares accessible
assets with that spending summed at zero real growth.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Literal

Zone = Literal["cut", "hold", "raise"]


@dataclass(frozen=True)
class GuardrailDecision:
    rate: float
    lower: float
    upper: float
    zone: Zone
    raise_trigger: float
    cut_trigger: float


def evaluate_guardrails(
    *,
    spend: float,
    investable: float,
    initial_rate: float,
    band: float,
) -> GuardrailDecision:
    rate = spend / investable
    lower = initial_rate * (1 - band)
    upper = initial_rate * (1 + band)
    zone: Zone = "cut" if rate > upper else "raise" if rate < lower else "hold"
    return GuardrailDecision(
        rate=rate,
        lower=lower,
        upper=upper,
        zone=zone,
        raise_trigger=spend / lower,
        cut_trigger=spend / upper,
    )


def bridge_need(*, today: date, unlock_year: int, amount_for: Callable[[int], float]) -> float:
    """The spending due from today through the last year before the
    unlock, at zero real growth: each calendar year takes amount_for's
    figure, in today's dollars. The current year counts only its months
    not yet complete — the in-progress month whole, the stance trailing
    spend takes on it — so the need shrinks month by month instead of
    dropping a year's spending every 1 January. The unlock year itself
    is never charged: the locked money is reachable by then."""
    total = 0.0
    for year in range(today.year, unlock_year):
        fraction = (13 - today.month) / 12 if year == today.year else 1.0
        total += fraction * amount_for(year)
    return total
