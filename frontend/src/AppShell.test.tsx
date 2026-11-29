import { fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import { ACCOUNTS, LEDGER_PAGE, ledgerPage } from './test/fixtures.ts'
import { stubApi, stubMatchMedia } from './test/stubs.ts'
import App from './App.tsx'

const EMPTY_BUDGET_MONTH = {
  month: '2026-06',
  baseline: 0,
  total_spent: 0,
  safe_to_spend: 0,
  categories: [],
  activity: [],
}

const EMPTY_BUDGET_YEAR = { year: 2026, data_start: null, months: [] }

beforeEach(() => {
  window.history.pushState({}, '', '/')
  stubApi({
    '/api/health': { status: 'ok', version: '1.2.3' },
    '/api/accounts': [],
    '/api/ledger': ledgerPage([]),
    '/api/net-worth': { current: null, yoy: null, series: [] },
    '/api/budget-month': EMPTY_BUDGET_MONTH,
    '/api/budget-year': EMPTY_BUDGET_YEAR,
    '/api/funds': [],
    '/api/fund-entries': [],
    '/api/categories': [],
    '/api/quick-links': [],
    '/api/guardrails': null,
    '/api/sourcing': null,
    '/api/forecast': null,
    '/api/spend-bands': [],
    '/api/mortgage': null,
    // The Settings view's config fetches, as a fresh database answers.
    '/api/assumptions': null,
    '/api/spend-plan': null,
    '/api/social-security': [],
    '/api/tax-params': [],
  })
})

describe('App shell navigation', () => {
  it('navigates to a view when its sidebar item is clicked', () => {
    render(<App />)

    fireEvent.click(screen.getByRole('link', { name: 'Guardrails' }))

    expect(
      screen.getByRole('heading', { level: 1, name: 'Spending guardrails' }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('view-guardrails')).toBeInTheDocument()
  })

  it('renders each of the ten views as it navigates through the sidebar', () => {
    render(<App />)

    const views: Array<[string, string]> = [
      ['Ledger entries', 'view-ledger'],
      ['Safe-to-spend', 'view-safe-to-spend'],
      ['Budget report', 'view-budget-report'],
      ['Funds & goals', 'view-funds'],
      ['Guardrails', 'view-guardrails'],
      ['Withdrawal sourcing', 'view-withdrawals'],
      ['Longevity forecast', 'view-forecast'],
      ['Mortgage', 'view-mortgage'],
      ['Settings & data', 'view-settings'],
      ['Dashboard', 'view-dashboard'],
    ]
    for (const [label, testId] of views) {
      fireEvent.click(screen.getByRole('link', { name: label }))
      expect(screen.getByTestId(testId)).toBeInTheDocument()
    }
  })

  it('deep-links straight to a view from the URL', () => {
    window.history.pushState({}, '', '/ledger')

    render(<App />)

    expect(
      screen.getByRole('heading', { level: 1, name: 'Ledger entries' }),
    ).toBeInTheDocument()
    expect(screen.getByTestId('view-ledger')).toBeInTheDocument()
  })

  it('shows the deployed backend version under the month label', async () => {
    render(<App />)

    const nav = screen.getByRole('navigation', { name: 'Primary' })
    expect(await within(nav).findByText('v1.2.3')).toBeInTheDocument()
  })

  it('marks only the active nav item with aria-current', () => {
    render(<App />)

    const dashboard = screen.getByRole('link', { name: 'Dashboard' })
    const funds = screen.getByRole('link', { name: 'Funds & goals' })
    expect(dashboard).toHaveAttribute('aria-current', 'page')
    expect(funds).not.toHaveAttribute('aria-current')

    fireEvent.click(funds)

    expect(funds).toHaveAttribute('aria-current', 'page')
    expect(dashboard).not.toHaveAttribute('aria-current')
  })
})

describe('Responsive shell', () => {
  it('centers the main column and pads it responsively', () => {
    render(<App />)

    const main = screen.getByRole('main')
    expect(main).toHaveClass('mx-auto', 'px-4', 'sm:px-9')
  })

  it('pads the header responsively', () => {
    render(<App />)

    expect(screen.getByRole('banner')).toHaveClass('px-4', 'sm:px-9')
  })

  it('widens the main column on wide screens', () => {
    render(<App />)

    expect(screen.getByRole('main')).toHaveClass(
      'max-w-[1180px]',
      'xl:max-w-[1500px]',
      '2xl:max-w-[1800px]',
      '3xl:max-w-[2200px]',
    )
  })
})

describe('Mobile nav drawer', () => {
  it('hides the desktop sidebar below the lg breakpoint', () => {
    render(<App />)

    expect(screen.getByRole('navigation', { name: 'Primary' })).toHaveClass(
      'hidden',
      'lg:flex',
    )
  })

  it('exposes a menu button and no drawer until it is opened', () => {
    render(<App />)

    expect(screen.getByRole('button', { name: 'Open menu' })).toHaveClass(
      'lg:hidden',
    )
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
  })

  it('opens the drawer with the nav links when the menu button is clicked', () => {
    render(<App />)

    fireEvent.click(screen.getByRole('button', { name: 'Open menu' }))

    const drawer = screen.getByRole('dialog', { name: 'Menu' })
    expect(within(drawer).getByRole('link', { name: 'Guardrails' })).toBeInTheDocument()
  })

  it('navigates and closes the drawer when a drawer link is clicked', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Open menu' }))

    const drawer = screen.getByRole('dialog', { name: 'Menu' })
    fireEvent.click(within(drawer).getByRole('link', { name: 'Guardrails' }))

    expect(screen.getByTestId('view-guardrails')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
  })

  it('closes the drawer when the backdrop is clicked', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Open menu' }))

    fireEvent.click(screen.getByRole('button', { name: 'Close menu' }))

    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
  })
})

describe('Header net worth', () => {
  it('shows the live net worth from the API', async () => {
    stubApi({
      '/api/health': { status: 'ok', version: '1.2.3' },
      '/api/net-worth': { current: 1_744_000, yoy: 0.017, series: [] },
      '/api/budget-month': EMPTY_BUDGET_MONTH,
      '/api/budget-year': EMPTY_BUDGET_YEAR,
      '/api/funds': [],
      '/api/fund-entries': [],
      '/api/guardrails': null,
      '/api/forecast': null,
    })

    render(<App />)

    // The dashboard hero shows the same figure; scope to the header.
    const header = screen.getByRole('banner')
    expect(await within(header).findByText('$1,744,000.00')).toBeInTheDocument()
  })

  it('shows the investable total beside net worth', async () => {
    stubApi({
      '/api/health': { status: 'ok', version: '1.2.3' },
      '/api/net-worth': {
        current: 1_744_000,
        investable: 1_250_000,
        yoy: 0.017,
        series: [],
      },
      '/api/budget-month': EMPTY_BUDGET_MONTH,
      '/api/budget-year': EMPTY_BUDGET_YEAR,
      '/api/funds': [],
      '/api/fund-entries': [],
      '/api/guardrails': null,
      '/api/forecast': null,
    })

    render(<App />)

    const header = screen.getByRole('banner')
    expect(within(header).getByText('Investable')).toBeInTheDocument()
    expect(await within(header).findByText('$1,250,000.00')).toBeInTheDocument()
  })

  it('refreshes the readout after saving balances on the ledger view', async () => {
    const routes: Record<string, unknown> = {
      '/api/health': { status: 'ok', version: '1.2.3' },
      '/api/accounts': ACCOUNTS,
      '/api/ledger': LEDGER_PAGE,
      '/api/quick-links': [],
      '/api/net-worth': {
        current: 1_744_000,
        investable: 1_250_000,
        yoy: 0.017,
        series: [],
      },
      '/api/budget-month': EMPTY_BUDGET_MONTH,
      '/api/budget-year': EMPTY_BUDGET_YEAR,
      '/api/funds': [],
      '/api/fund-entries': [],
      '/api/guardrails': null,
      '/api/forecast': null,
      '/api/balance-entries': { id: 999 },
    }
    stubApi(routes)
    render(<App />)
    fireEvent.click(screen.getByRole('link', { name: 'Ledger entries' }))
    await screen.findByRole('button', { name: 'Save balance' })

    // The server's totals move once the new entry lands.
    routes['/api/net-worth'] = {
      current: 1_754_000,
      investable: 1_260_000,
      yoy: 0.023,
      series: [],
    }
    fireEvent.click(screen.getByRole('button', { name: 'Save balance' }))

    expect(await screen.findByText('$1,754,000.00')).toBeInTheDocument()
    const header = screen.getByRole('banner')
    expect(await within(header).findByText('$1,260,000.00')).toBeInTheDocument()
  })
})

describe('Header stats by width', () => {
  const stubTotals = () =>
    stubApi({
      '/api/health': { status: 'ok', version: '1.2.3' },
      '/api/net-worth': {
        current: 1_744_000,
        investable: 1_250_000,
        yoy: 0.017,
        series: [],
      },
      '/api/budget-month': EMPTY_BUDGET_MONTH,
      '/api/budget-year': EMPTY_BUDGET_YEAR,
      '/api/funds': [],
      '/api/fund-entries': [],
      '/api/guardrails': null,
      '/api/forecast': null,
    })

  it('keeps the phone header to net worth alone, at full strength', async () => {
    stubMatchMedia(false)
    stubTotals()

    render(<App />)

    const header = screen.getByRole('banner')
    const netWorth = await within(header).findByText('$1,744,000.00')
    expect(netWorth).not.toHaveClass('text-muted')
    expect(within(header).queryByText('Investable')).not.toBeInTheDocument()
    expect(within(header).queryByText('$1,250,000.00')).not.toBeInTheDocument()
  })

  it('mutes net worth from md up, where Investable leads', async () => {
    stubTotals()

    render(<App />)

    const header = screen.getByRole('banner')
    expect(await within(header).findByText('$1,744,000.00')).toHaveClass(
      'text-muted',
    )
    expect(within(header).getByText('$1,250,000.00')).not.toHaveClass(
      'text-muted',
    )
  })
})
