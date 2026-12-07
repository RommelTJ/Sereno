import type { ReactNode } from 'react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import ActivityFeed from '../components/ActivityFeed.tsx'
import { fundsMini, stsBarPct, ytdSummary } from '../dashboard.ts'
import { totalParked } from '../funds.ts'
import {
  bridgeZoneCopy,
  coverageMarkerLeftPct,
  formatCoverage,
  formatRate,
  isBridgeShort,
  isReadiness,
  markerLeftPct,
  zoneCopy,
} from '../guardrails.ts'
import { formatUsd, todayIso } from '../ledger.ts'
import { useNetWorth } from '../netWorth.ts'
import type {
  BudgetMonth,
  BudgetYear,
  Forecast,
  Fund,
  Guardrails,
  NetWorthPoint,
} from '../api.ts'
import {
  fetchBudgetMonth,
  fetchBudgetYear,
  fetchForecast,
  fetchFunds,
  fetchGuardrails,
} from '../api.ts'
import { formatMillions, verdict } from '../forecast.ts'

// "▲ 5.7%" / "▼ 2.3%" — the API's yoy is a fraction vs. the same month a
// year earlier (null until 12 months of history exist).
const yoyLabel = (yoy: number) =>
  `${yoy >= 0 ? '▲' : '▼'} ${Math.abs(yoy * 100).toFixed(1)}%`

// The YoY baseline month: a year before the newest series point,
// e.g. "2026-06" → "Jun 2025".
function baselineLabel(series: NetWorthPoint[]): string {
  const [year, month] = series[series.length - 1].month.split('-').map(Number)
  return new Date(year - 1, month - 1).toLocaleDateString('en-US', {
    month: 'short',
    year: 'numeric',
  })
}

function Sparkline({ series }: { series: NetWorthPoint[] }) {
  const max = Math.max(...series.map((point) => point.net_worth))
  return (
    <div className="mt-6 flex h-[70px] items-end gap-[7px]">
      {series.map((point) => (
        <div
          key={point.month}
          data-testid="spark-bar"
          className="flex-1 rounded-t-[3px] bg-accent/40"
          style={{ height: `${(point.net_worth / max) * 100}%` }}
        />
      ))}
    </div>
  )
}

function NetWorthHero() {
  const { netWorth } = useNetWorth()
  return (
    <div className="relative overflow-hidden rounded-hero bg-sidebar p-7 text-white">
      <p className="text-[11px] font-semibold tracking-[1.4px] text-sidebar-muted-2 uppercase">
        Net worth
      </p>
      <p className="num mt-1.5 text-4xl leading-none font-extrabold tracking-[-1.5px] text-hero-green sm:text-[52px]">
        {netWorth?.current != null ? formatUsd(netWorth.current) : '$—'}
      </p>
      {netWorth?.yoy != null && (
        <div className="mt-2 flex items-center gap-2.5">
          <span className="num rounded-pill bg-accent px-2.5 py-[3px] text-[13px] font-bold">
            {yoyLabel(netWorth.yoy)}
          </span>
          {netWorth.series.length > 0 && (
            <span className="text-[13px] text-sidebar-muted">
              vs. {baselineLabel(netWorth.series)}
            </span>
          )}
        </div>
      )}
      {netWorth != null && netWorth.series.length > 0 && (
        <Sparkline series={netWorth.series} />
      )}
    </div>
  )
}

// Deep-link card shell.
function CardLink({
  to,
  label,
  className = 'rounded-card p-[22px]',
  children,
}: {
  to: string
  label: string
  className?: string
  children: ReactNode
}) {
  return (
    <Link
      to={to}
      className={`block border border-card-border bg-card ${className}`}
    >
      <p className="text-[11px] font-semibold tracking-[1.2px] text-muted-2 uppercase">
        {label}
      </p>
      {children}
    </Link>
  )
}

function SafeToSpendCard({ budget }: { budget: BudgetMonth | null }) {
  return (
    <CardLink
      to="/safe-to-spend"
      label="Safe-to-spend"
      className="flex flex-col justify-between rounded-hero p-[26px]"
    >
      <div>
        <p className="num mt-1.5 text-3xl leading-none font-extrabold tracking-[-1px] text-accent sm:text-[44px]">
          {budget != null ? formatUsd(budget.safe_to_spend) : '$—'}
        </p>
        <p className="mt-2 text-[12.5px] text-muted">free after bills & funds</p>
      </div>
      <div className="mt-4.5 h-2 overflow-hidden rounded-[5px] bg-track">
        <div
          data-testid="sts-bar"
          className="h-full bg-accent"
          style={{ width: `${budget != null ? stsBarPct(budget) : 0}%` }}
        />
      </div>
      <p className="mt-2 text-xs text-muted-2">See the full breakdown →</p>
    </CardLink>
  )
}

// The card shows the worse of the two guardrails, one measure at a
// time: when the bridge is the binding one the number, the gauge, and
// the zone are all the bridge's — coverage against its own thresholds —
// and otherwise all the rate's. A verdict never sits over the other
// guardrail's number, so a rate inside its band is never marked in the
// green segment under a cut that came from the bridge.
function GuardrailCard({ guardrails }: { guardrails: Guardrails | null }) {
  const bridge = guardrails?.binding === 'bridge' ? guardrails.bridge : null
  const cut = bridge ? isBridgeShort(bridge.zone) : guardrails?.zone === 'cut'
  const figure =
    guardrails == null
      ? '—'
      : bridge
        ? formatCoverage(bridge.coverage)
        : formatRate(guardrails.rate)
  const markerLeft =
    guardrails == null
      ? null
      : bridge
        ? coverageMarkerLeftPct(
            bridge.coverage,
            bridge.cut_coverage,
            bridge.raise_coverage,
          )
        : markerLeftPct(guardrails.rate, guardrails.lower, guardrails.upper)
  return (
    <CardLink to="/guardrails" label="Spend guardrail">
      <p
        className={`num mt-1.5 text-[30px] font-extrabold ${
          guardrails != null ? (cut ? 'text-red' : 'text-accent') : 'text-muted-2'
        }`}
      >
        {figure}
      </p>
      <p className="text-xs text-muted">
        {bridge ? 'bridge coverage' : 'withdrawal rate'}
      </p>
      <div className="relative mt-3.5 flex h-[9px] overflow-hidden rounded-[6px] border border-card-border">
        <div className="flex-1 bg-red-soft-2" />
        <div className="flex-2 bg-green-soft-2" />
        <div className="flex-1 bg-amber-soft" />
        {markerLeft != null && (
          <div
            data-testid="guardrail-marker"
            className="absolute top-0 h-full w-0.5 bg-ink"
            style={{ left: `${markerLeft}%` }}
          />
        )}
      </div>
      <p
        className={`mt-3 text-[13px] font-bold ${
          guardrails != null ? (cut ? 'text-red' : 'text-accent') : 'text-muted-2'
        }`}
      >
        {guardrails != null ? (
          <>
            <span>
              {bridge
                ? bridgeZoneCopy(bridge.zone).status
                : zoneCopy(guardrails.zone, guardrails.spend).status}
            </span>
            {bridge && (
              <span className="font-normal text-muted-2"> · bridge</span>
            )}
            {isReadiness(guardrails.drawdown_start, todayIso()) && (
              <span className="font-normal text-muted-2"> · readiness</span>
            )}
          </>
        ) : (
          'no spend plan yet'
        )}
      </p>
    </CardLink>
  )
}

function LongevityCard({ forecast }: { forecast: Forecast | null }) {
  if (forecast == null) {
    return (
      <CardLink to="/forecast" label="Longevity">
        <p className="mt-1.5 text-[22px] leading-tight font-extrabold text-muted-2">
          —
        </p>
        <p className="mt-2 text-[12.5px] font-bold text-muted-2">
          no forecast yet
        </p>
      </CardLink>
    )
  }
  const outcome = verdict(forecast.run_out_age)
  return (
    <CardLink to="/forecast" label="Longevity">
      <p
        className={`mt-1.5 text-[22px] leading-tight font-extrabold ${
          outcome.ok ? 'text-accent' : 'text-red'
        }`}
      >
        {outcome.headline}
      </p>
      <p className="mt-2 text-[12.5px] text-muted">
        at {formatUsd(forecast.spend)}/yr
      </p>
      <p className="num mt-2.5 text-[13px]">
        ~{formatMillions(forecast.balance_at_100)}{' '}
        <span className="text-muted-2">projected at age 100</span>
      </p>
    </CardLink>
  )
}

function BudgetReportCard({ report }: { report: BudgetYear | null }) {
  const summary = report != null ? ytdSummary(report) : null
  if (summary == null) {
    return (
      <CardLink to="/report" label="Budget report">
        <p className="num mt-1.5 text-[30px] font-extrabold text-muted-2">—</p>
        <p className="mt-2 text-[12.5px] font-bold text-muted-2">
          no data yet
        </p>
      </CardLink>
    )
  }
  const under = summary.cumulative >= 0
  return (
    <CardLink to="/report" label="Budget report">
      <p
        className={`num mt-1.5 text-[30px] font-extrabold ${
          under ? 'text-accent' : 'text-red'
        }`}
      >
        {formatUsd(Math.abs(summary.cumulative))}
      </p>
      <p className="text-xs text-muted">
        {under ? 'under plan' : 'over plan'} ({summary.months}{' '}
        {summary.months === 1 ? 'month' : 'months'})
      </p>
      <p className="mt-3 text-[12.5px] text-muted-2">
        See the month-by-month trail →
      </p>
    </CardLink>
  )
}

function FundsCard({ funds }: { funds: Fund[] | null }) {
  return (
    <CardLink to="/funds" label="Funds & goals">
      <p className="num mt-1.5 text-[30px] font-extrabold">
        {funds != null ? formatUsd(totalParked(funds)) : '$—'}
      </p>
      {funds != null && (
        <p className="text-xs text-muted">
          parked across {funds.length} funds
        </p>
      )}
      <div className="mt-3.5 flex flex-col gap-[7px]">
        {fundsMini(funds ?? []).map((fund) => (
          <div key={fund.id} className="flex justify-between text-xs">
            <span className="text-muted">{fund.name}</span>
            <span className="num text-muted-2">{fund.right}</span>
          </div>
        ))}
      </div>
    </CardLink>
  )
}

function RecentActivity({
  budget,
  funds,
}: {
  budget: BudgetMonth | null
  funds: Fund[] | null
}) {
  return (
    <div className="mt-5 rounded-card border border-card-border bg-card px-6 py-2">
      <div className="flex items-center justify-between border-b border-hairline pt-4 pb-2.5">
        <p className="text-sm font-bold">Recent activity</p>
        <Link
          to="/safe-to-spend"
          className="text-[12.5px] font-semibold text-accent"
        >
          Add an item →
        </Link>
      </div>
      {budget != null && (
        <ActivityFeed current={budget} funds={funds ?? []} />
      )}
    </div>
  )
}

function Dashboard() {
  const [budget, setBudget] = useState<BudgetMonth | null>(null)
  const [budgetYear, setBudgetYear] = useState<BudgetYear | null>(null)
  const [funds, setFunds] = useState<Fund[] | null>(null)
  const [guardrails, setGuardrails] = useState<Guardrails | null>(null)
  const [forecast, setForecast] = useState<Forecast | null>(null)

  useEffect(() => {
    void fetchBudgetMonth().then(setBudget)
    void fetchBudgetYear().then(setBudgetYear)
    void fetchFunds().then(setFunds)
    void fetchGuardrails().then(setGuardrails)
    void fetchForecast().then(setForecast)
  }, [])

  return (
    <div data-testid="view-dashboard">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1.5fr_1fr]">
        <NetWorthHero />
        <SafeToSpendCard budget={budget} />
      </div>
      <div className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
        <BudgetReportCard report={budgetYear} />
        <GuardrailCard guardrails={guardrails} />
        <LongevityCard forecast={forecast} />
        <FundsCard funds={funds} />
      </div>
      <RecentActivity budget={budget} funds={funds} />
    </div>
  )
}

export default Dashboard
