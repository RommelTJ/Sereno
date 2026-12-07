import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import NetWorthProvider from '../components/NetWorthProvider.tsx'
import { coverageMarkerLeftPct, markerLeftPct } from '../guardrails.ts'
import {
  BRIDGE,
  BUDGET_MONTH,
  BUDGET_YEAR,
  FORECAST,
  FUNDS,
  GUARDRAILS,
  NET_WORTH,
} from '../test/fixtures.ts'
import { stubApi } from '../test/stubs.ts'
import Dashboard from './Dashboard.tsx'

const renderDashboard = () =>
  render(
    <MemoryRouter>
      <NetWorthProvider>
        <Dashboard />
      </NetWorthProvider>
    </MemoryRouter>,
  )

// The wired dashboard fetches all six APIs; tests override per route.
const stubDashboard = (routes: Record<string, unknown> = {}) =>
  stubApi({
    '/api/net-worth': NET_WORTH,
    '/api/budget-month': BUDGET_MONTH,
    '/api/funds': FUNDS,
    '/api/guardrails': GUARDRAILS,
    '/api/forecast': FORECAST,
    '/api/budget-year': BUDGET_YEAR,
    ...routes,
  })

describe('Net worth hero', () => {
  it('shows the current net worth from the API', async () => {
    stubDashboard()
    renderDashboard()

    expect(await screen.findByText('$1,744,000.00')).toBeInTheDocument()
  })

  it('shows a rising YoY pill with the baseline month', async () => {
    stubDashboard()
    renderDashboard()

    expect(await screen.findByText('▲ 5.7%')).toBeInTheDocument()
    expect(screen.getByText('vs. Jun 2025')).toBeInTheDocument()
  })

  it('shows a falling YoY pill when the change is negative', async () => {
    stubDashboard({ '/api/net-worth': { ...NET_WORTH, yoy: -0.023 } })
    renderDashboard()

    expect(await screen.findByText('▼ 2.3%')).toBeInTheDocument()
  })

  it('renders one sparkline bar per series month, scaled to the max', async () => {
    stubDashboard()
    renderDashboard()

    const bars = await screen.findAllByTestId('spark-bar')
    expect(bars).toHaveLength(12)
    expect(bars[11].style.height).toBe('100%')
    expect(bars[0].style.height).toBe(`${(1_480_000 / 1_744_000) * 100}%`)
  })

  it('shows a placeholder and no pill before any data exists', async () => {
    stubDashboard({
      '/api/net-worth': { current: null, yoy: null, series: [] },
    })
    renderDashboard()

    expect(await screen.findByText('$—')).toBeInTheDocument()
    expect(screen.queryByText(/[▲▼]/)).not.toBeInTheDocument()
    expect(screen.queryAllByTestId('spark-bar')).toHaveLength(0)
  })

  it('omits the pill when under 12 months of history', async () => {
    stubDashboard({
      '/api/net-worth': {
        current: 1_744_000,
        yoy: null,
        series: NET_WORTH.series.slice(-3),
      },
    })
    renderDashboard()

    expect(await screen.findByText('$1,744,000.00')).toBeInTheDocument()
    expect(screen.queryByText(/[▲▼]/)).not.toBeInTheDocument()
  })
})

describe('Safe-to-spend card', () => {
  it('deep-links and shows the live headline from the budget API', async () => {
    stubDashboard()
    renderDashboard()

    const card = screen.getByRole('link', { name: /safe-to-spend/i })
    expect(card).toHaveAttribute('href', '/safe-to-spend')
    expect(await within(card).findByText('$3,670.00')).toBeInTheDocument()
  })

  it('fills the progress bar with the safe-to-spend share of the baseline', async () => {
    stubDashboard()
    renderDashboard()

    const bar = await screen.findByTestId('sts-bar')
    expect(bar.style.width).toBe(`${(3_670 / 5_200) * 100}%`)
  })
})

describe('Spend guardrail card', () => {
  it('deep-links and shows the live rate, marker, and status', async () => {
    stubDashboard()
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    expect(card).toHaveAttribute('href', '/guardrails')
    expect(await within(card).findByText('3.00%')).toBeInTheDocument()
    expect(within(card).getByText('Hold steady')).toBeInTheDocument()
    const marker = within(card).getByTestId('guardrail-marker')
    expect(marker.style.left).toBe(`${markerLeftPct(0.03, 0.02352, 0.03528)}%`)
  })

  it('turns red when the rate breaches the upper rail', async () => {
    stubDashboard({
      '/api/guardrails': { ...GUARDRAILS, spend: 60_000, rate: 0.04, zone: 'cut' },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    const rate = await within(card).findByText('4.00%')
    expect(rate).toHaveClass('text-red')
    expect(within(card).getByText('Cut ~10%')).toBeInTheDocument()
  })

  it('keeps a muted placeholder before a plan exists', async () => {
    stubDashboard({ '/api/guardrails': null })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    expect(await within(card).findByText('—')).toBeInTheDocument()
    expect(within(card).getByText('no spend plan yet')).toBeInTheDocument()
    expect(within(card).queryByTestId('guardrail-marker')).not.toBeInTheDocument()
  })

  it('marks a pre-drawdown zone as readiness', async () => {
    // The fixture has no drawdown scheduled, so the status must not
    // imply a live trigger.
    stubDashboard()
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    await within(card).findByText('Hold steady')
    expect(within(card).getByText('· readiness')).toBeInTheDocument()
  })

  it('drops the readiness mark once drawdown is live', async () => {
    stubDashboard({
      '/api/guardrails': { ...GUARDRAILS, drawdown_start: '2026-01-01' },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    await within(card).findByText('Hold steady')
    expect(within(card).queryByText('· readiness')).not.toBeInTheDocument()
  })

  it('shows the bridge zone when the bridge is the binding guardrail', async () => {
    // The rate holds, but the money reachable today does not cover the
    // spending due before the unlock: the card shows the worse of the two.
    stubDashboard({
      '/api/guardrails': {
        ...GUARDRAILS,
        bridge: { ...BRIDGE, zone: 'cut', coverage: 0.92 },
        binding: 'bridge',
      },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    const status = await within(card).findByText('Cut ~10%')
    expect(status.parentElement).toHaveClass('text-red')
    expect(within(card).getByText('· bridge')).toBeInTheDocument()
    expect(within(card).queryByText('Hold steady')).not.toBeInTheDocument()
  })

  it('shows the bridge coverage as the number when the bridge binds', async () => {
    // One measure at a time: a cut verdict from the bridge sits over
    // the bridge's own number, never over a rate that is holding.
    stubDashboard({
      '/api/guardrails': {
        ...GUARDRAILS,
        bridge: { ...BRIDGE, zone: 'cut', coverage: 0.92 },
        binding: 'bridge',
      },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    expect(await within(card).findByText('0.92×')).toHaveClass('text-red')
    expect(within(card).getByText('bridge coverage')).toBeInTheDocument()
    expect(within(card).queryByText('3.00%')).not.toBeInTheDocument()
    expect(within(card).queryByText('withdrawal rate')).not.toBeInTheDocument()
  })

  it('places the marker on a coverage gauge when the bridge binds', async () => {
    stubDashboard({
      '/api/guardrails': {
        ...GUARDRAILS,
        bridge: { ...BRIDGE, zone: 'cut', coverage: 0.92 },
        binding: 'bridge',
      },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    await within(card).findByText('Cut ~10%')
    // The rate (3.00%) sits mid-band; the marker follows the coverage
    // against its own thresholds instead, into the cut segment.
    const marker = within(card).getByTestId('guardrail-marker')
    expect(marker.style.left).toBe(`${coverageMarkerLeftPct(0.92, 1, 1.5)}%`)
    expect(marker.style.left).not.toBe(
      `${markerLeftPct(0.03, 0.02352, 0.03528)}%`,
    )
  })

  it('shows an uncovered floor from the bridge', async () => {
    stubDashboard({
      '/api/guardrails': {
        ...GUARDRAILS,
        bridge: { ...BRIDGE, zone: 'floor_short', coverage: 0.4, floor_coverage: 0.93 },
        binding: 'bridge',
      },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    const status = await within(card).findByText('Floor not covered')
    expect(status.parentElement).toHaveClass('text-red')
    expect(within(card).getByText('0.40×')).toHaveClass('text-red')
    expect(within(card).getByText('bridge coverage')).toBeInTheDocument()
    const marker = within(card).getByTestId('guardrail-marker')
    expect(marker.style.left).toBe(`${coverageMarkerLeftPct(0.4, 1, 1.5)}%`)
  })

  it('keeps the rate zone when the rate is the binding guardrail', async () => {
    stubDashboard({
      '/api/guardrails': {
        ...GUARDRAILS,
        spend: 60_000,
        rate: 0.04,
        zone: 'cut',
        bridge: BRIDGE,
        binding: 'rate',
      },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    expect(await within(card).findByText('Cut ~10%')).toBeInTheDocument()
    expect(within(card).queryByText('· bridge')).not.toBeInTheDocument()
    expect(within(card).getByText('4.00%')).toBeInTheDocument()
    expect(within(card).getByText('withdrawal rate')).toBeInTheDocument()
    expect(within(card).queryByText('bridge coverage')).not.toBeInTheDocument()
  })

  it('keeps the rate zone when the two guardrails agree', async () => {
    stubDashboard({
      '/api/guardrails': { ...GUARDRAILS, bridge: BRIDGE, binding: null },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /spend guardrail/i })
    const status = await within(card).findByText('Hold steady')
    expect(status.parentElement).toHaveClass('text-accent')
    expect(within(card).queryByText('· bridge')).not.toBeInTheDocument()
    expect(within(card).getByText('3.00%')).toBeInTheDocument()
    expect(within(card).getByText('withdrawal rate')).toBeInTheDocument()
    const marker = within(card).getByTestId('guardrail-marker')
    expect(marker.style.left).toBe(`${markerLeftPct(0.03, 0.02352, 0.03528)}%`)
  })
})

describe('Longevity card', () => {
  it('deep-links and shows the live verdict, spend, and age-100 balance', async () => {
    stubDashboard()
    renderDashboard()

    const card = screen.getByRole('link', { name: /longevity/i })
    expect(card).toHaveAttribute('href', '/forecast')
    expect(await within(card).findByText("You don't run out.")).toBeInTheDocument()
    expect(within(card).getByText('at $45,000.00/yr')).toBeInTheDocument()
    expect(within(card).getByText('~$5.51M')).toBeInTheDocument()
    expect(within(card).getByText('projected at age 100')).toBeInTheDocument()
  })

  it('turns red when the money runs out early', async () => {
    stubDashboard({
      '/api/forecast': { ...FORECAST, spend: 90_000, run_out_age: 72, balance_at_100: 0 },
    })
    renderDashboard()

    const card = screen.getByRole('link', { name: /longevity/i })
    const headline = await within(card).findByText('Lasts to age 71')
    expect(headline).toHaveClass('text-red')
    expect(within(card).getByText('at $90,000.00/yr')).toBeInTheDocument()
  })

  it('keeps a muted placeholder before the forecast can run', async () => {
    stubDashboard({ '/api/forecast': null })
    renderDashboard()

    const card = screen.getByRole('link', { name: /longevity/i })
    expect(await within(card).findByText('no forecast yet')).toBeInTheDocument()
    expect(within(card).queryByText("You don't run out.")).not.toBeInTheDocument()
  })
})

describe('Funds & goals card', () => {
  it('deep-links and shows the live total parked from the funds API', async () => {
    stubDashboard()
    renderDashboard()

    const card = screen.getByRole('link', { name: /funds & goals/i })
    expect(card).toHaveAttribute('href', '/funds')
    expect(await within(card).findByText('$24,200.00')).toBeInTheDocument()
    expect(within(card).getByText('parked across 3 funds')).toBeInTheDocument()
  })

  it('lists the top three funds with their percent to target', async () => {
    stubDashboard()
    renderDashboard()

    const card = screen.getByRole('link', { name: /funds & goals/i })
    expect(await within(card).findByText('Emergency fund')).toBeInTheDocument()
    expect(within(card).getByText('33%')).toBeInTheDocument()
    expect(within(card).getByText('Bike fund')).toBeInTheDocument()
    expect(within(card).getByText('100%')).toBeInTheDocument()
  })

  it('shows an open-ended fund by its balance instead of a percent', async () => {
    stubDashboard()
    renderDashboard()

    const card = screen.getByRole('link', { name: /funds & goals/i })
    expect(await within(card).findByText('Travel fund')).toBeInTheDocument()
    expect(within(card).getByText('$4,200.00')).toBeInTheDocument()
  })
})

describe('Budget report card', () => {
  it('deep-links and shows the variance through the last complete month', async () => {
    stubDashboard()
    renderDashboard()

    const card = await screen.findByRole('link', { name: /budget report/i })
    expect(card).toHaveAttribute('href', '/report')
    // The fixture's July is provisional, so the headline stops at June's
    // cumulative and July never counts toward the coverage.
    expect(await within(card).findByText('$1,850.00')).toBeInTheDocument()
    expect(within(card).getByText('$1,850.00')).toHaveClass('text-accent')
    expect(within(card).getByText('under plan (4 months)')).toBeInTheDocument()
  })

  it('reads red and "over plan" when spending runs ahead of the plan', async () => {
    const months = BUDGET_YEAR.months.map((row) =>
      row.month === '2025-06' ? { ...row, cumulative_variance: -430 } : row,
    )
    stubDashboard({ '/api/budget-year': { ...BUDGET_YEAR, months } })
    renderDashboard()

    const card = await screen.findByRole('link', { name: /budget report/i })
    expect(await within(card).findByText('$430.00')).toBeInTheDocument()
    expect(within(card).getByText('$430.00')).toHaveClass('text-red')
    expect(within(card).getByText('over plan (4 months)')).toBeInTheDocument()
  })

  it('shows a muted placeholder before any complete month exists', async () => {
    stubDashboard({
      '/api/budget-year': {
        ...BUDGET_YEAR,
        data_start: null,
        months: BUDGET_YEAR.months.slice(0, 2),
      },
    })
    renderDashboard()

    const card = await screen.findByRole('link', { name: /budget report/i })
    expect(await within(card).findByText('no data yet')).toBeInTheDocument()
  })
})

describe('Recent activity', () => {
  it('renders a spending row with its category emoji and ink amount', async () => {
    stubDashboard()
    renderDashboard()

    expect(await screen.findByText('Groceries · Jun 10')).toBeInTheDocument()
    expect(screen.getByText('🛒')).toBeInTheDocument()
    expect(screen.getByText('Groceries')).toBeInTheDocument()
    expect(screen.getByText('−$387.00').className).toContain('text-ink')
  })

  it('renders a treat in red when its category is over budget', async () => {
    stubDashboard()
    renderDashboard()

    expect(await screen.findByText('Poke — treat yourself')).toBeInTheDocument()
    expect(screen.getByText('Entertainment · Jun 26')).toBeInTheDocument()
    expect(screen.getByText('−$28.40').className).toContain('text-red')
  })

  it('renders a fund-funded expense with the fund emoji on the debit tile', async () => {
    // A fund-funded spend posts no category, so the fund's name rides the
    // category slot: the emoji resolves from the funds list, but the row
    // stays a debit — money leaving the household — and can never be a
    // treat, since there is no envelope to overspend.
    stubDashboard({
      '/api/budget-month': {
        ...BUDGET_MONTH,
        activity: [
          {
            type: 'expense',
            id: 31,
            txn_date: '2026-06-12',
            amount: 850,
            category: 'Emergency fund',
            source: null,
            source_label: null,
            note: 'New water heater',
          },
        ],
      },
    })
    renderDashboard()

    const rows = await screen.findAllByTestId('activity-row')
    expect(within(rows[0]).getByText('New water heater')).toBeInTheDocument()
    expect(
      within(rows[0]).getByText('Emergency fund · Jun 12'),
    ).toBeInTheDocument()
    expect(within(rows[0]).getByText('🚨')).toHaveClass('bg-tile')
    expect(within(rows[0]).getByText('−$850.00').className).toContain('text-ink')
  })

  it('renders a funding row with a green amount and the funded month', async () => {
    stubDashboard()
    renderDashboard()

    expect(await screen.findByText('Spouse paycheck')).toBeInTheDocument()
    expect(screen.getByText('Funds June · May 27')).toBeInTheDocument()
    expect(screen.getByText('💵')).toBeInTheDocument()
    expect(screen.getByText('+$2,400.00').className).toContain('text-accent')
  })

  it('titles an income row by its source label with the note in the subtitle', async () => {
    stubDashboard({
      '/api/budget-month': {
        ...BUDGET_MONTH,
        activity: [
          {
            type: 'income',
            id: 21,
            txn_date: '2026-06-12',
            amount: 350,
            category: null,
            source: 'transfer_in',
            source_label: 'Freelance invoice',
            note: 'June retainer',
          },
        ],
      },
    })
    renderDashboard()

    const rows = await screen.findAllByTestId('activity-row')
    expect(within(rows[0]).getByText('Freelance invoice')).toBeInTheDocument()
    expect(
      within(rows[0]).getByText('Funds June · Jun 12 · June retainer'),
    ).toBeInTheDocument()
  })

  it('keeps a note-only income title without repeating it in the subtitle', async () => {
    // A row created before source_label existed (or by an API client that
    // only sent a note): the note serves as the title, so the subtitle
    // must not repeat it.
    stubDashboard({
      '/api/budget-month': {
        ...BUDGET_MONTH,
        activity: [
          {
            type: 'income',
            id: 22,
            txn_date: '2026-06-12',
            amount: 350,
            category: null,
            source: 'transfer_in',
            source_label: null,
            note: 'Brokerage withdrawal',
          },
        ],
      },
    })
    renderDashboard()

    const rows = await screen.findAllByTestId('activity-row')
    expect(
      within(rows[0]).getByText('Brokerage withdrawal'),
    ).toBeInTheDocument()
    expect(within(rows[0]).getByText('Funds June · Jun 12')).toBeInTheDocument()
  })

  it('falls back to the source when an income row has no label or note', async () => {
    stubDashboard({
      '/api/budget-month': {
        ...BUDGET_MONTH,
        activity: [
          {
            type: 'income',
            id: 23,
            txn_date: '2026-06-12',
            amount: 12.34,
            category: null,
            source: 'interest',
            source_label: null,
            note: null,
          },
        ],
      },
    })
    renderDashboard()

    const rows = await screen.findAllByTestId('activity-row')
    expect(within(rows[0]).getByText('interest')).toBeInTheDocument()
  })

  it('renders a fund row with its fund emoji and parked tone', async () => {
    stubDashboard()
    renderDashboard()

    const rows = await screen.findAllByTestId('activity-row')
    const fundRow = rows[2]
    expect(within(fundRow).getByText('Emergency fund')).toBeInTheDocument()
    expect(within(fundRow).getByText('Funding · Jun 1')).toBeInTheDocument()
    // The emoji resolves from the funds list, like an expense's resolves
    // from its envelope; parked money is neither income nor spending.
    expect(within(fundRow).getByText('🚨')).toHaveClass('bg-amber-soft')
    expect(within(fundRow).getByText('−$500.00').className).toContain('text-muted')
  })

  it('renders a release with a plus and a fallback icon for an archived fund', async () => {
    stubDashboard({
      '/api/budget-month': {
        ...BUDGET_MONTH,
        activity: [
          {
            type: 'fund',
            id: 11,
            txn_date: '2026-06-18',
            amount: -200,
            category: 'Piano fund',
            source: 'top_up',
            note: null,
          },
        ],
      },
    })
    renderDashboard()

    // 'Piano fund' is archived, so GET /api/funds no longer lists it —
    // the row keeps its name but falls back to the generic icon.
    const rows = await screen.findAllByTestId('activity-row')
    expect(within(rows[0]).getByText('💰')).toBeInTheDocument()
    expect(within(rows[0]).getByText('+$200.00').className).toContain('text-muted')
  })

  it('deep-links the header to add an item on the safe-to-spend view', async () => {
    stubDashboard()
    renderDashboard()

    const link = await screen.findByRole('link', { name: 'Add an item →' })
    expect(link).toHaveAttribute('href', '/safe-to-spend')
  })

  it('renders every item in the current month, uncapped', async () => {
    stubDashboard({
      '/api/budget-month': {
        ...BUDGET_MONTH,
        activity: Array.from({ length: 7 }, (_, i) => ({
          type: 'expense',
          id: i + 1,
          txn_date: `2026-06-${String(20 - i).padStart(2, '0')}`,
          amount: 10 + i,
          category: 'Groceries',
          source: null,
          note: null,
        })),
      },
    })
    renderDashboard()

    expect(await screen.findAllByTestId('activity-row')).toHaveLength(7)
  })

  it('sections the feed under a dated month header', async () => {
    stubDashboard()
    renderDashboard()

    expect(await screen.findByText('June 2026')).toBeInTheDocument()
  })

  it('pages the previous month onto the feed', async () => {
    const routes: Record<string, unknown> = {
      '/api/net-worth': NET_WORTH,
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-year': BUDGET_YEAR,
      '/api/funds': FUNDS,
      '/api/guardrails': GUARDRAILS,
      '/api/forecast': FORECAST,
    }
    const fetchMock = stubApi(routes)
    renderDashboard()
    const button = await screen.findByRole('button', { name: '← May 2026' })

    // The stub reads routes at call time, so the next budget-month fetch
    // returns May — its own categories, so May emojis resolve from May.
    routes['/api/budget-month'] = {
      ...BUDGET_MONTH,
      month: '2026-05',
      categories: [
        {
          id: 9,
          name: 'Utilities',
          emoji: '🔌',
          planned: 200,
          spent: 118.21,
          remaining: 81.79,
          modified_seq: null,
        },
      ],
      activity: [
        {
          type: 'expense',
          id: 77,
          txn_date: '2026-05-12',
          amount: 118.21,
          category: 'Utilities',
          source: null,
          note: null,
        },
      ],
    }
    fireEvent.click(button)

    expect(await screen.findByText('May 2026')).toBeInTheDocument()
    expect(screen.getByText('🔌')).toBeInTheDocument()
    expect(screen.getByText('Utilities · May 12')).toBeInTheDocument()
    expect(
      fetchMock.mock.calls.some(
        ([input]) => input === '/api/budget-month?month=2026-05',
      ),
    ).toBe(true)
    // The button reappears at the new bottom, one month further back.
    expect(
      screen.getByRole('button', { name: '← April 2026' }),
    ).toBeInTheDocument()
  })

  it('pages the next month onto the feed', async () => {
    const routes: Record<string, unknown> = {
      '/api/net-worth': NET_WORTH,
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-year': BUDGET_YEAR,
      '/api/funds': FUNDS,
      '/api/guardrails': GUARDRAILS,
      '/api/forecast': FORECAST,
    }
    const fetchMock = stubApi(routes)
    renderDashboard()
    const button = await screen.findByRole('button', { name: 'July 2026 →' })

    // The stub reads routes at call time, so the next budget-month fetch
    // returns July — its own categories, so July emojis resolve from July.
    routes['/api/budget-month'] = {
      ...BUDGET_MONTH,
      month: '2026-07',
      categories: [
        {
          id: 9,
          name: 'Utilities',
          emoji: '🔌',
          planned: 200,
          spent: 118.21,
          remaining: 81.79,
          modified_seq: null,
        },
      ],
      activity: [
        {
          type: 'expense',
          id: 88,
          txn_date: '2026-07-03',
          amount: 118.21,
          category: 'Utilities',
          source: null,
          note: null,
        },
      ],
    }
    fireEvent.click(button)

    expect(await screen.findByText('July 2026')).toBeInTheDocument()
    expect(screen.getByText('🔌')).toBeInTheDocument()
    expect(screen.getByText('Utilities · Jul 3')).toBeInTheDocument()
    expect(
      fetchMock.mock.calls.some(
        ([input]) => input === '/api/budget-month?month=2026-07',
      ),
    ).toBe(true)
    // The future month prepends: July's section renders above June's.
    expect(
      screen
        .getAllByText(/^(June|July) 2026$/)
        .map((header) => header.textContent),
    ).toEqual(['July 2026', 'June 2026'])
    // The button reappears at the top, one month further forward.
    expect(
      screen.getByRole('button', { name: 'August 2026 →' }),
    ).toBeInTheDocument()
  })

  it('keeps the empty state when the month has no activity', async () => {
    stubDashboard({
      '/api/budget-month': { ...BUDGET_MONTH, activity: [] },
    })
    renderDashboard()

    expect(await screen.findByText('Recent activity')).toBeInTheDocument()
    expect(
      screen.getByText('No activity yet — spending and funding items land here.'),
    ).toBeInTheDocument()
  })
})

describe('Responsive layout', () => {
  it('stacks both dashboard grids into one column on narrow screens', async () => {
    stubDashboard()
    renderDashboard()
    await screen.findByText('$1,744,000.00')

    const view = screen.getByTestId('view-dashboard')
    expect(view.children[0]).toHaveClass(
      'grid-cols-1',
      'lg:grid-cols-[1.5fr_1fr]',
    )
    expect(view.children[1]).toHaveClass(
      'grid-cols-1',
      'sm:grid-cols-2',
      'lg:grid-cols-4',
    )
  })

  it('scales the hero figures down on narrow screens', async () => {
    stubDashboard()
    renderDashboard()

    const netWorth = await screen.findByText('$1,744,000.00')
    expect(netWorth).toHaveClass('text-4xl', 'sm:text-[52px]')
    const card = screen.getByRole('link', { name: /safe-to-spend/i })
    expect(within(card).getByText('$3,670.00')).toHaveClass(
      'text-3xl',
      'sm:text-[44px]',
    )
  })
})

describe('Activity rows on the dashboard', () => {
  it('are read-only — tapping opens no edit form', async () => {
    // Editing lives on Safe-to-spend (the issue's screen); the dashboard
    // feed stays a glanceable read.
    stubDashboard()
    renderDashboard()

    const rows = await screen.findAllByTestId('activity-row')
    fireEvent.click(rows[0])
    expect(screen.queryByTestId('expense-edit-form')).not.toBeInTheDocument()
    expect(screen.queryByTestId('income-edit-form')).not.toBeInTheDocument()
  })
})
