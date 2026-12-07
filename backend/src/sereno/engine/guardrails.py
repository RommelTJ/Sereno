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

# The bridge's zones: the three above, plus floor_short for the case
# where even the floor is not covered — a spending cut no longer fixes
# that, and income or an early-access method is the only lever left.
BridgeZone = Literal["floor_short", "cut", "hold", "raise"]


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


# Which of the two guardrails is the stricter, strictest zone first.
Binding = Literal["rate", "bridge"]

_STRICTNESS: dict[BridgeZone, int] = {"raise": 0, "hold": 1, "cut": 2, "floor_short": 3}


def binding_guardrail(rate_zone: Zone, bridge_zone: BridgeZone | None) -> Binding | None:
    """The guardrail whose zone is the stricter — the one a decision
    has to respect, since room to raise on one measure is not room to
    raise. None when they agree, or when there is no bridge to read."""
    if bridge_zone is None or bridge_zone == rate_zone:
        return None
    return "bridge" if _STRICTNESS[bridge_zone] > _STRICTNESS[rate_zone] else "rate"


@dataclass(frozen=True)
class BridgeDecision:
    coverage: float
    floor_coverage: float | None
    zone: BridgeZone
    raise_trigger: float
    cut_trigger: float
    floor_trigger: float | None


def evaluate_bridge(
    *,
    accessible: float,
    need: float,
    floor_need: float | None,
    raise_coverage: float,
    cut_coverage: float,
) -> BridgeDecision:
    """Coverage is accessible ÷ need, read against the configured
    thresholds with the same strict comparisons as the rate rails: on a
    threshold holds. Below the floor need the zone is floor_short
    whatever the thresholds say. The triggers are the accessible-asset
    levels where each zone flips for the need as it stands today — it
    falls every year as the unlock approaches, so they are never
    permanent safe levels. A missing floor leaves its fields null and
    the fourth zone unreachable. The caller guards need > 0."""
    coverage = accessible / need
    zone: BridgeZone
    if floor_need and accessible < floor_need:
        zone = "floor_short"
    elif coverage < cut_coverage:
        zone = "cut"
    elif coverage > raise_coverage:
        zone = "raise"
    else:
        zone = "hold"
    return BridgeDecision(
        coverage=coverage,
        floor_coverage=accessible / floor_need if floor_need else None,
        zone=zone,
        raise_trigger=raise_coverage * need,
        cut_trigger=cut_coverage * need,
        floor_trigger=floor_need or None,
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
