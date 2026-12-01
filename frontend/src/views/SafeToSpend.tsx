import { useEffect, useState } from 'react'
import type { BudgetMonth, ExpenseInput, Fund, IncomeInput } from '../api.ts'
import {
  createExpense,
  createIncome,
  fetchBudgetMonth,
  fetchFunds,
} from '../api.ts'
import {
  envelopeView,
  leftoverLine,
  monthYearLabel,
  nextMonth,
  previousMonth,
} from '../budget.ts'
import ActivityFeed from '../components/ActivityFeed.tsx'
import EnvelopesCard from '../components/EnvelopesCard.tsx'
import FloatingAdd from '../components/FloatingAdd.tsx'
import IncomeForm from '../components/IncomeForm.tsx'
import FundsCard from '../components/FundsCard.tsx'
import SpendingForm from '../components/SpendingForm.tsx'
import { formatUsd } from '../ledger.ts'
import { useMediaQuery } from '../useMediaQuery.ts'

// The theme's --breakpoint-3col (index.css), where the view earns its
// third column and the add-forms get it.
const THREE_COLUMNS = '(min-width: 97.5rem)'

// Two lines ride under the formula pill on the current month's hero only.
// The free line says what is left once every envelope takes the rest of
// its plan — the number a one-off purchase is weighed against; a past
// month has nothing left to reserve. The leftover line answers what to do
// with last month's remainder, a question a past month's hero never asks.
function Hero({
  safeToSpend,
  free,
  leftover,
}: {
  safeToSpend: number
  free: { free: number; reserved: number } | null
  leftover: string | null
}) {
  return (
    <div
      data-testid="sts-hero"
      className="rounded-hero bg-sidebar p-[26px] text-center text-white md:col-span-2 3col:col-span-3"
    >
      <p className="text-[11px] font-semibold tracking-[1.4px] text-sidebar-muted-2 uppercase">
        Safe-to-spend
      </p>
      <p className="num mt-1 text-4xl leading-none font-extrabold tracking-[-1.5px] text-hero-green sm:text-[56px]">
        {formatUsd(safeToSpend)}
      </p>
      <p className="mt-2.5 inline-block rounded-pill border border-sidebar-active px-3.5 py-[5px] text-[11.5px] text-sidebar-muted">
        total cash − bills due − money in funds
      </p>
      {free && (
        <p
          data-testid="free-after-envelopes"
          className="num mt-3 text-[12.5px] font-medium text-sidebar-muted"
        >
          {formatUsd(free.free)} free after envelopes ·{' '}
          {formatUsd(free.reserved)} still reserved
        </p>
      )}
      {leftover && (
        <p
          data-testid="leftover-line"
          className="mt-3 text-[12.5px] font-medium text-sidebar-muted"
        >
          {leftover}
        </p>
      )}
    </div>
  )
}

function SafeToSpend() {
  const [budget, setBudget] = useState<BudgetMonth | null>(null)
  // Last month's closing figure, read only while the view stands on the
  // current month — the leftover line's left-hand number.
  const [previous, setPrevious] = useState<BudgetMonth | null>(null)
  const [funds, setFunds] = useState<Fund[] | null>(null)
  // The viewed month — null is the current month (the initial view), so
  // the default view's requests stay exactly what they were before the
  // pager existed.
  const [viewMonth, setViewMonth] = useState<string | null>(null)
  const [paging, setPaging] = useState(false)
  // The month the view opened to — the server names it on the first load.
  // Paged means the view stands anywhere else, whichever way it got there.
  const [homeMonth, setHomeMonth] = useState<string | null>(null)
  // The Activity feed's envelope filter, set by tapping an envelope row.
  // Only the id is stored — the envelope itself derives from the viewed
  // month's categories, so a refetch never leaves stale figures behind.
  const [filterId, setFilterId] = useState<number | null>(null)
  const threeColumns = useMediaQuery(THREE_COLUMNS)
  const filterEnvelope =
    budget?.categories.find((category) => category.id === filterId) ?? null

  // Rollover entries are dated into the new month, so the previous
  // month's own hero never sees them: the unassigned remainder is last
  // month's safe-to-spend minus this month's rollover_assigned, and only
  // the current month reads it. Paged, the line has nothing to say.
  useEffect(() => {
    setPaging(true)
    void fetchBudgetMonth(viewMonth ?? undefined)
      .then((next) => {
        setBudget(next)
        setHomeMonth((home) => home ?? next.month)
        if (viewMonth !== null) {
          setPrevious(null)
          return
        }
        return fetchBudgetMonth(previousMonth(next.month)).then(setPrevious)
      })
      .finally(() => setPaging(false))
  }, [viewMonth])

  // The add and edit paths refetch last month on the same rule — a spend
  // posted or moved into last month changes what it left.
  const loadPrevious = (current: BudgetMonth) =>
    viewMonth === null
      ? fetchBudgetMonth(previousMonth(current.month)).then(setPrevious)
      : Promise.resolve(setPrevious(null))

  useEffect(() => {
    void fetchFunds().then(setFunds)
  }, [])

  // Stepping the pager clears the envelope filter — an old month may not
  // carry the filtered envelope at all.
  const page = (month: string) => {
    setFilterId(null)
    setViewMonth(month)
  }

  const addExpense = async (input: ExpenseInput) => {
    await createExpense(input)
    // A fund-funded spend draws the fund down server-side, so the funds
    // card refreshes alongside the hero and envelopes; a spend posted to
    // last month moves its closing figure, so the leftover line follows.
    const [nextBudget, nextFunds] = await Promise.all([
      fetchBudgetMonth(viewMonth ?? undefined),
      fetchFunds(),
    ])
    setBudget(nextBudget)
    setFunds(nextFunds)
    await loadPrevious(nextBudget)
  }

  const addIncome = async (input: IncomeInput) => {
    await createIncome(input)
    // A drawn income lowers its fund server-side, so the funds card
    // refreshes alongside the hero and envelopes.
    const [nextBudget, nextFunds] = await Promise.all([
      fetchBudgetMonth(viewMonth ?? undefined),
      fetchFunds(),
    ])
    setBudget(nextBudget)
    setFunds(nextFunds)
    await loadPrevious(nextBudget)
  }

  // An item edit or delete can touch anything: the hero and envelopes, a
  // fund's balance (fund-funded corrections), and last month's leftover
  // (a reassigned budget month) — so everything refetches.
  const refresh = async () => {
    const [nextBudget, nextFunds] = await Promise.all([
      fetchBudgetMonth(viewMonth ?? undefined),
      fetchFunds(),
    ])
    setBudget(nextBudget)
    setFunds(nextFunds)
    await loadPrevious(nextBudget)
  }

  // onAdded runs once a post lands — the floating panel closes on it.
  const spendingForm = (onAdded?: () => void) =>
    budget &&
    funds && (
      <SpendingForm
        key={`spend-${budget.month}`}
        categories={budget.categories}
        funds={funds}
        month={budget.month}
        paged={homeMonth != null && budget.month !== homeMonth}
        onAdd={async (input) => {
          await addExpense(input)
          onAdded?.()
        }}
      />
    )
  const incomeForm = (onAdded?: () => void) =>
    budget &&
    funds && (
      <IncomeForm
        key={`income-${budget.month}`}
        funds={funds}
        month={budget.month}
        onAdd={async (input) => {
          await addIncome(input)
          onAdded?.()
        }}
      />
    )

  // Three columns only where each one clears 400px — the 3col breakpoint
  // in the theme carries that arithmetic. Below it the add-forms leave the
  // grid for a floating panel, so logging an entry never means scrolling
  // past the envelopes and the whole activity feed.
  return (
    <div
      data-testid="view-safe-to-spend"
      className="grid grid-cols-1 items-start gap-5 md:grid-cols-2 3col:grid-cols-3"
    >
      {budget && funds && (
        <>
          <div
            data-testid="month-pager"
            className="flex items-center justify-between md:col-span-2 3col:col-span-3"
          >
            <button
              type="button"
              aria-label="Previous month"
              disabled={paging}
              onClick={() => page(previousMonth(budget.month))}
              className="min-h-[44px] min-w-[44px] cursor-pointer rounded-[8px] border border-input-border bg-card px-4 text-[13px] font-semibold text-muted disabled:opacity-60"
            >
              ←
            </button>
            <p data-testid="month-pager-label" className="text-sm font-bold">
              {monthYearLabel(budget.month)}
            </p>
            <button
              type="button"
              aria-label="Next month"
              disabled={paging}
              onClick={() => page(nextMonth(budget.month))}
              className="min-h-[44px] min-w-[44px] cursor-pointer rounded-[8px] border border-input-border bg-card px-4 text-[13px] font-semibold text-muted disabled:opacity-60"
            >
              →
            </button>
          </div>
          <Hero
            safeToSpend={budget.safe_to_spend}
            free={
              homeMonth != null && budget.month === homeMonth
                ? {
                    free: budget.free_after_envelopes,
                    reserved: budget.envelopes_reserved,
                  }
                : null
            }
            leftover={
              homeMonth != null && budget.month === homeMonth && previous
                ? leftoverLine(previous, budget.rollover_assigned)
                : null
            }
          />
          <div className="flex flex-col gap-5">
            <EnvelopesCard
              month={budget.month}
              envelopes={budget.categories}
              selectedId={filterId}
              onSelect={(envelope) =>
                setFilterId((id) => (id === envelope.id ? null : envelope.id))
              }
            />
            <FundsCard funds={funds} />
          </div>
          <section
            data-testid="sts-activity"
            className="rounded-card border border-card-border bg-card px-6 py-2"
          >
            <div className="flex items-center justify-between border-b border-hairline pt-4 pb-2.5">
              <p className="text-sm font-bold">Activity</p>
              {filterEnvelope && (
                <button
                  type="button"
                  data-testid="activity-filter-chip"
                  onClick={() => setFilterId(null)}
                  className="cursor-pointer rounded-pill border border-input-border bg-tile px-3 py-[5px] text-[11.5px] font-semibold text-muted"
                >
                  Filtering: {envelopeView(filterEnvelope).label} ✕
                </button>
              )}
            </div>
            <ActivityFeed
              current={budget}
              funds={funds}
              onChanged={refresh}
              filter={filterEnvelope}
              pager={false}
            />
          </section>
          {threeColumns ? (
            <div className="flex flex-col gap-5">
              {spendingForm()}
              {incomeForm()}
            </div>
          ) : (
            <FloatingAdd
              renderForm={(kind, close) =>
                kind === 'spending' ? spendingForm(close) : incomeForm(close)
              }
            />
          )}
        </>
      )}
    </div>
  )
}

export default SafeToSpend
