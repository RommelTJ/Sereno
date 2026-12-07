import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type {
  Account,
  Bridge as BridgeData,
  Guardrails as GuardrailsData,
} from '../api.ts'
import { fetchAccounts, fetchGuardrails } from '../api.ts'
import {
  anchorCopy,
  bridgeHorizon,
  bridgeZoneCopy,
  drawdownStatus,
  floorSourceCopy,
  formatCoverage,
  formatRate,
  hasInvestableAccount,
  isBridgeShort,
  markerLeftPct,
  sliderBounds,
  spendBasisCopy,
  zoneCopy,
} from '../guardrails.ts'
import { formatUsd, todayIso } from '../ledger.ts'

function Kpi({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <p className="text-[11px] font-semibold tracking-[1.2px] text-muted-2 uppercase">
        {label}
      </p>
      {children}
    </div>
  )
}

function Band({ guardrails }: { guardrails: GuardrailsData }) {
  return (
    <div className="mt-7">
      <div className="flex justify-between text-[11px] font-semibold text-muted-2">
        <span>CUT 10%</span>
        <span>HOLD</span>
        <span>RAISE 10%</span>
      </div>
      <div className="relative mt-[7px] flex h-[30px] overflow-hidden rounded-[9px] border border-card-border">
        <div className="flex flex-1 items-center justify-center bg-red-soft-2 text-[10.5px] text-red-text">
          &gt;{formatRate(guardrails.upper)}
        </div>
        <div className="flex-2 bg-green-soft-2" />
        <div className="flex flex-1 items-center justify-center bg-amber-soft text-[10.5px] text-amber-text">
          &lt;{formatRate(guardrails.lower)}
        </div>
        <div
          data-testid="guardrails-marker"
          className="absolute top-0 h-full w-[3px] bg-ink"
          style={{
            left: `${markerLeftPct(guardrails.rate, guardrails.lower, guardrails.upper)}%`,
          }}
        />
      </div>
      <div className="mt-[5px] flex justify-between text-[10.5px] text-muted-2">
        <span>upper guardrail {formatRate(guardrails.upper)}</span>
        <span>lower guardrail {formatRate(guardrails.lower)}</span>
      </div>
    </div>
  )
}

// Marks whichever guardrail reads stricter — the one a decision has to
// respect when the two disagree.
function BindingBadge() {
  return (
    <span className="mb-1.5 inline-block rounded-full border border-current px-2 py-[1px] text-[10.5px] font-semibold tracking-[0.6px] text-muted uppercase">
      Binding
    </span>
  )
}

function Bridge({ bridge, binding }: { bridge: BridgeData; binding: boolean }) {
  const short = isBridgeShort(bridge.zone)
  const copy = bridgeZoneCopy(bridge.zone)
  return (
    <div
      data-testid="guardrails-bridge"
      className="mt-5 rounded-card border border-card-border bg-card p-[26px]"
    >
      <p className="text-[13px] font-bold">
        Bridge to age {bridge.first_unlock_age}
      </p>
      <p className="mt-0.5 text-[11.5px] text-muted-2">
        Does the money reachable today last until the locked accounts open?
      </p>

      <div className="mt-4 flex flex-wrap gap-6">
        <Kpi label="Accessible assets">
          <p className="num text-[26px] font-extrabold">
            {formatUsd(bridge.accessible)}
          </p>
          <p className="text-[10.5px] text-muted-2">ungated accounts plus cash</p>
        </Kpi>
        <Kpi label="Due before unlock">
          <p
            data-testid="guardrails-bridge-need"
            className="num text-[26px] font-extrabold"
          >
            {formatUsd(bridge.need)}
          </p>
          <p className="text-[10.5px] text-muted-2">{bridgeHorizon(bridge)}</p>
        </Kpi>
        <Kpi label="Coverage">
          <p
            data-testid="guardrails-bridge-coverage"
            className={`num text-[26px] font-extrabold ${short ? 'text-red' : 'text-accent'}`}
          >
            {formatCoverage(bridge.coverage)}
          </p>
          {bridge.floor_coverage != null && (
            <p className="text-[10.5px] text-muted-2">
              floor {formatCoverage(bridge.floor_coverage)}
            </p>
          )}
        </Kpi>
      </div>

      <div
        data-testid="guardrails-bridge-banner"
        className={`mt-[22px] rounded-[13px] border p-[18px] ${
          short ? 'border-red bg-red-soft' : 'border-accent bg-green-soft'
        }`}
      >
        {binding && <BindingBadge />}
        <p className={`text-lg font-extrabold ${short ? 'text-red' : 'text-accent'}`}>
          {copy.message}
        </p>
        <p className="mt-[5px] text-[12.5px] text-muted">{copy.sub}</p>
      </div>

      <div className="mt-[18px] grid grid-cols-1 gap-3.5 text-[12.5px] sm:grid-cols-2">
        <div
          data-testid="guardrails-bridge-raise-trigger"
          className="rounded-[11px] bg-amber-soft p-[13px]"
        >
          <b>Raise trigger</b>
          <br />
          If accessible assets rise to{' '}
          <b className="num">{formatUsd(bridge.raise_trigger)}</b> (
          {formatCoverage(bridge.raise_coverage)}) → room to raise ~10%.
        </div>
        <div
          data-testid="guardrails-bridge-cut-trigger"
          className="rounded-[11px] bg-red-soft-2 p-[13px]"
        >
          <b>Cut trigger</b>
          <br />
          If accessible assets fall to{' '}
          <b className="num">{formatUsd(bridge.cut_trigger)}</b> (
          {formatCoverage(bridge.cut_coverage)}) → cut spend ~10%.
        </div>
        {bridge.floor_trigger != null && bridge.floor != null && (
          <div
            data-testid="guardrails-bridge-floor-trigger"
            className="rounded-[11px] bg-red-soft-2 p-[13px] sm:col-span-2"
          >
            <b>Floor</b>
            <br />
            Below <b className="num">{formatUsd(bridge.floor_trigger)}</b> even
            floor spending — {formatUsd(bridge.floor)}/yr,{' '}
            {floorSourceCopy(bridge.floor_source)} — is not covered, and a cut
            no longer fixes it.
          </div>
        )}
      </div>
      <p className="mt-3 text-[11.5px] text-muted-2">
        These levels are for {bridge.trigger_year} only. The spending still
        due falls every year as the unlock approaches, so they are not
        permanent safe levels.
      </p>
    </div>
  )
}

function Guardrails() {
  const [guardrails, setGuardrails] = useState<GuardrailsData | null>()
  const [accounts, setAccounts] = useState<Account[]>()
  const [spend, setSpend] = useState<number | null>(null)

  useEffect(() => {
    void fetchAccounts().then(setAccounts)
    void fetchGuardrails().then(setGuardrails)
  }, [])

  const trySpend = (value: number) => {
    setSpend(value)
    void fetchGuardrails(value).then(setGuardrails)
  }

  if (guardrails === undefined || accounts === undefined) {
    return <div data-testid="view-guardrails" className="max-w-[860px]" />
  }

  if (guardrails === null) {
    return (
      <div data-testid="view-guardrails" className="max-w-[860px]">
        <div
          data-testid="guardrails-empty"
          className="rounded-card border border-card-border bg-card p-[26px] text-[13.5px] text-muted"
        >
          {hasInvestableAccount(accounts) ? (
            <>
              Guardrails need a spend plan — an annual target and the
              at-retirement withdrawal rate — plus at least one month of
              balances. Set both on the{' '}
              <Link to="/settings" className="text-accent underline">
                Assumptions card under Settings &amp; data
              </Link>
              , then enter this month's balances in Ledger entries.
            </>
          ) : (
            <>
              No accounts are marked investable yet, so there is no
              portfolio to measure a withdrawal rate against. Use Edit on
              each investment account under Settings &amp; data to set its
              kind, investable flag, and withdrawal priority.
            </>
          )}
        </div>
      </div>
    )
  }

  const cut = guardrails.zone === 'cut'
  const copy = zoneCopy(guardrails.zone, guardrails.spend)
  const bounds = sliderBounds(guardrails)
  const basis = spendBasisCopy(guardrails)

  return (
    <div data-testid="view-guardrails" className="max-w-[860px]">
      <div className="rounded-card border border-card-border bg-card p-[26px]">
        <div className="flex flex-wrap gap-6">
          <Kpi label="Investable portfolio">
            <p className="num text-[26px] font-extrabold">
              {formatUsd(guardrails.investable)}
            </p>
          </Kpi>
          <Kpi label={basis.label}>
            <p className="num text-[26px] font-extrabold">
              {formatUsd(guardrails.spend)}
            </p>
            {basis.note && (
              <p className="text-[10.5px] text-muted-2">{basis.note}</p>
            )}
          </Kpi>
          <Kpi label="Withdrawal rate">
            <p
              data-testid="guardrails-rate"
              className={`num text-[26px] font-extrabold ${cut ? 'text-red' : 'text-accent'}`}
            >
              {formatRate(guardrails.rate)}
            </p>
          </Kpi>
          <div className="ml-auto self-center text-right text-[11.5px] text-muted-2">
            <p>Guyton-Klinger ±{Math.round(guardrails.band * 100)}%</p>
            <p>{anchorCopy(guardrails)}</p>
            <p>4% ceiling {formatUsd(guardrails.four_percent_spend)}</p>
            <p>{drawdownStatus(guardrails.drawdown_start, todayIso())}</p>
          </div>
        </div>

        <Band guardrails={guardrails} />

        <div
          data-testid="guardrails-banner"
          className={`mt-[22px] rounded-[13px] border p-[18px] ${
            cut ? 'border-red bg-red-soft' : 'border-accent bg-green-soft'
          }`}
        >
          {guardrails.binding === 'rate' && <BindingBadge />}
          <p className={`text-lg font-extrabold ${cut ? 'text-red' : 'text-accent'}`}>
            {copy.message}
          </p>
          <p className="mt-[5px] text-[12.5px] text-muted">{copy.sub}</p>
        </div>

        <div className="mt-5">
          <div className="flex justify-between text-xs text-muted">
            <span>Drag to test a spend level</span>
            <span className="num font-bold text-ink">
              {formatUsd(spend ?? guardrails.spend)}/yr
            </span>
          </div>
          <input
            data-testid="guardrails-slider"
            type="range"
            min={bounds.min}
            max={bounds.max}
            step={bounds.step}
            value={spend ?? guardrails.spend}
            onChange={(event) => trySpend(Number(event.target.value))}
            className="mt-2 w-full accent-accent"
          />
        </div>

        <div className="mt-[18px] grid grid-cols-1 gap-3.5 text-[12.5px] sm:grid-cols-2">
          <div
            data-testid="guardrails-raise-trigger"
            className="rounded-[11px] bg-amber-soft p-[13px]"
          >
            <b>Raise trigger</b>
            <br />
            If portfolio rises to{' '}
            <b className="num">{formatUsd(guardrails.raise_trigger)}</b> →
            raise spend ~10%.
          </div>
          <div
            data-testid="guardrails-cut-trigger"
            className="rounded-[11px] bg-red-soft-2 p-[13px]"
          >
            <b>Cut trigger</b>
            <br />
            If portfolio falls to{' '}
            <b className="num">{formatUsd(guardrails.cut_trigger)}</b> → cut
            spend ~10%.
          </div>
        </div>
      </div>

      {guardrails.bridge && (
        <Bridge
          bridge={guardrails.bridge}
          binding={guardrails.binding === 'bridge'}
        />
      )}
    </div>
  )
}

export default Guardrails
