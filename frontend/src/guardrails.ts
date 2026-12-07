// Display derivations for the Guardrails screen and the Dashboard card.
// All financial math comes from GET /api/guardrails — these helpers only
// turn the engine's numbers into marker positions, slider bounds, and
// copy. The Zone type lives here so the api layer and both views share
// one definition.

import type { Account } from './api.ts'
import { formatUsd } from './ledger.ts'

export type Zone = 'cut' | 'hold' | 'raise'

// The bridge guardrail's zones: the three above, plus floor_short when
// even floor spending is not covered to the unlock — a cut no longer
// fixes that. Binding names whichever guardrail reads stricter.
export type BridgeZone = 'floor_short' | 'cut' | 'hold' | 'raise'
export type Binding = 'rate' | 'bridge'

// How the anchor behaves at drawdown: 'fixed' keeps the entered rate
// for good; 'stamp_at_drawdown' replaces it with the actual rate the
// first time guardrails are read on or after drawdown_start.
export type AnchorMode = 'fixed' | 'stamp_at_drawdown'

// The engine's null can mean missing config/balances or an empty
// portfolio; the accounts tell those apart. With no active investable
// account, no amount of config or balances lights Guardrails up.
export function hasInvestableAccount(accounts: Account[]): boolean {
  return accounts.some((account) => account.active && account.is_investable)
}

// "0.0294" → "2.94%" — two decimals, so a rate near a rail never displays
// as equal to it while the zone says otherwise.
export function formatRate(rate: number): string {
  return `${(rate * 100).toFixed(2)}%`
}

// The band renders as fixed Cut | Hold | Raise zones (1:2:1). A scale
// spanning half a band-width past each rail makes those proportions
// exact, and it runs high-to-low so high rates land left, in Cut.
export function markerLeftPct(rate: number, lower: number, upper: number): number {
  const halfBand = (upper - lower) / 2
  const scaleLow = lower - halfBand
  const scaleHigh = upper + halfBand
  const pct = ((scaleHigh - rate) / (scaleHigh - scaleLow)) * 100
  return Math.max(2, Math.min(98, pct))
}

export interface SliderBounds {
  min: number
  max: number
  step: number
}

// Bounds derive from the band edges — half the raise-edge spend up to
// 1.5× the cut-edge spend — so the slider can always reach both rails,
// whatever the portfolio and plan sizes are. Widened to the annual
// target and the resolved spend when either falls outside — trailing
// actuals can land anywhere — and never below one step.
export function sliderBounds(guardrails: {
  lower: number
  upper: number
  investable: number
  annual_target: number
  spend: number
}): SliderBounds {
  const step = 1_000
  const { lower, upper, investable, annual_target, spend } = guardrails
  const min = Math.floor((0.5 * lower * investable) / step) * step
  const max = Math.ceil((1.5 * upper * investable) / step) * step
  const floor = Math.floor(Math.min(annual_target, spend) / step) * step
  const ceiling = Math.ceil(Math.max(annual_target, spend) / step) * step
  return {
    min: Math.max(step, Math.min(min, floor)),
    max: Math.max(max, ceiling),
    step,
  }
}

export interface SpendBasis {
  label: string
  note: string | null
}

// The KPI label and history note for the resolved spend. The annualized
// figure and the target fallback always name how much history exists —
// a short window must never be dressed up as a year of data.
export function spendBasisCopy(guardrails: {
  spend_source: 'actual' | 'annualized' | 'target' | 'what_if'
  spend_months: number
}): SpendBasis {
  if (guardrails.spend_source === 'actual') {
    return { label: 'Trailing 12-mo spend', note: 'actual spending, last 12 months' }
  }
  if (guardrails.spend_source === 'annualized') {
    return {
      label: 'Annualized spend',
      note: `annualized from ${guardrails.spend_months} of 12 months`,
    }
  }
  if (guardrails.spend_source === 'target') {
    return {
      label: 'Planned spend',
      note: `${guardrails.spend_months} of 12 months of spending history`,
    }
  }
  return { label: 'What-if spend', note: null }
}

// Before drawdown_start — or while none is set — the zone reports where
// you'd land, not a live Guyton-Klinger trigger. ISO dates compare
// lexicographically.
export function isReadiness(drawdownStart: string | null, today: string): boolean {
  return drawdownStart === null || drawdownStart > today
}

export function drawdownStatus(drawdownStart: string | null, today: string): string {
  return isReadiness(drawdownStart, today)
    ? "Readiness — drawdown hasn't started"
    : `Live — drawdown since ${drawdownStart}`
}

// The header's anchor line: the rate the band is centred on and how it
// got there. A stamp names the entered rate it replaced, so a stamp
// that loosened the band is visible instead of silent.
export function anchorCopy(guardrails: {
  initial_rate: number
  anchor_mode: AnchorMode
  entered_rate: number | null
  stamped_rate: number | null
}): string {
  if (guardrails.stamped_rate != null) {
    const stamped = `Anchor ${formatRate(guardrails.stamped_rate)} stamped at drawdown`
    return guardrails.entered_rate != null
      ? `${stamped} · entered ${formatRate(guardrails.entered_rate)}`
      : stamped
  }
  const mode =
    guardrails.anchor_mode === 'fixed' ? 'fixed' : 'stamps at drawdown'
  return `Anchor ${formatRate(guardrails.initial_rate)} · ${mode}`
}

export interface ZoneCopy {
  status: string
  message: string
  sub: string
}

// The recommendation banner and card-status copy per zone, from the
// design handoff: the ±band is the trigger, the ~10% change is the
// response — never a reset back to the band.
export function zoneCopy(zone: Zone, spend: number): ZoneCopy {
  if (zone === 'cut') {
    return {
      status: 'Cut ~10%',
      message: 'Trim spending ~10%',
      sub: 'Your rate is above the upper guardrail — the capital-preservation rule kicks in.',
    }
  }
  if (zone === 'raise') {
    return {
      status: 'Room to raise',
      message: 'You can raise spending ~10%',
      sub: 'Your rate is below the lower guardrail — the prosperity rule says you have room.',
    }
  }
  return {
    status: 'Hold steady',
    message: `Hold steady — keep spending ${formatUsd(spend)}`,
    sub: "You're inside both guardrails. No change recommended.",
  }
}

// "1.31274" → "1.31×" — coverage is accessible ÷ need, a multiple.
export function formatCoverage(coverage: number): string {
  return `${coverage.toFixed(2)}×`
}

// The Dashboard card's gauge when the bridge binds: the same fixed
// Cut | Hold | Raise zones (1:2:1), measured in coverage. Coverage is
// good when it is high, so this scale runs low-to-high — the cut
// threshold sits on the cut/hold boundary, the raise threshold on the
// hold/raise one, and a short bridge lands left, in Cut.
export function coverageMarkerLeftPct(
  coverage: number,
  cutCoverage: number,
  raiseCoverage: number,
): number {
  const halfBand = (raiseCoverage - cutCoverage) / 2
  const scaleLow = cutCoverage - halfBand
  const scaleHigh = raiseCoverage + halfBand
  const pct = ((coverage - scaleLow) / (scaleHigh - scaleLow)) * 100
  return Math.max(2, Math.min(98, pct))
}

// The two bridge zones that read red: the plan is not covered, or not
// even the floor is.
export function isBridgeShort(zone: BridgeZone): boolean {
  return zone === 'cut' || zone === 'floor_short'
}

// "9.3 years to 2036, at zero growth" — how far the bridge runs and the
// assumption its need is summed under.
export function bridgeHorizon(bridge: {
  years_to_unlock: number
  unlock_year: number
}): string {
  return `${bridge.years_to_unlock.toFixed(1)} years to ${bridge.unlock_year}, at zero growth`
}

export function floorSourceCopy(source: 'plan' | 'mandatory' | null): string {
  return source === 'plan' ? 'set on the plan' : 'mandatory envelopes'
}

// The bridge banner and card-status copy per zone. The response is the
// rate guardrail's ~10% in the three shared zones; floor_short has no
// spending response left to recommend.
export function bridgeZoneCopy(zone: BridgeZone): ZoneCopy {
  if (zone === 'floor_short') {
    return {
      status: 'Floor not covered',
      message: 'Even floor spending is not covered',
      sub: 'Accessible assets fall short of floor spending until the unlock. A spending cut no longer fixes this — income or an early-access method is the lever.',
    }
  }
  if (zone === 'cut') {
    return {
      status: 'Cut ~10%',
      message: 'Trim spending ~10%',
      sub: 'Accessible assets cover the spending due before the unlock below the cut threshold.',
    }
  }
  if (zone === 'raise') {
    return {
      status: 'Room to raise',
      message: 'The bridge has room to raise ~10%',
      sub: 'Accessible assets cover the spending due before the unlock above the raise threshold.',
    }
  }
  return {
    status: 'Hold steady',
    message: 'The bridge is covered',
    sub: 'Accessible assets cover the spending due before the unlock, inside both thresholds.',
  }
}
