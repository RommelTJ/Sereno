import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import type { BudgetMonth } from '../api.ts'
import { todayIso } from '../ledger.ts'
import { BUDGET_MONTH, FUNDS, MAY_BUDGET_MONTH } from '../test/fixtures.ts'
import {
  stubApi,
  stubMatchMedia,
  stubVisualViewport,
} from '../test/stubs.ts'
import SafeToSpend from './SafeToSpend.tsx'

const postBody = (fetchMock: ReturnType<typeof stubApi>, path: string) => {
  const call = fetchMock.mock.calls.find(([input]) => input === path)
  return call ? JSON.parse(call[1]?.body as string) : undefined
}

// The fund rows link to Funds & Goals, so the view renders under a router;
// the /funds stand-in shows where a click landed.
function FundsStandIn() {
  const location = useLocation()
  return <p data-testid="funds-location">{location.search}</p>
}

const renderSafeToSpend = () =>
  render(
    <MemoryRouter initialEntries={['/safe-to-spend']}>
      <Routes>
        <Route path="/safe-to-spend" element={<SafeToSpend />} />
        <Route path="/funds" element={<FundsStandIn />} />
      </Routes>
    </MemoryRouter>,
  )

const expenseBody = (fetchMock: ReturnType<typeof stubApi>) =>
  postBody(fetchMock, '/api/expenses')

// A month whose envelopes carry the given modified_seq by id — the rest
// stay untouched.
const withModified = (
  budget: BudgetMonth,
  seqs: Record<number, number>,
): BudgetMonth => ({
  ...budget,
  categories: budget.categories.map((category) => ({
    ...category,
    modified_seq: seqs[category.id] ?? null,
  })),
})

const envelopeLabels = () =>
  screen
    .getAllByTestId('envelope-row')
    .map((row) => row.querySelector('span')?.textContent)

beforeEach(() => {
  stubApi({ '/api/budget-month': BUDGET_MONTH, '/api/funds': FUNDS })
})

describe('Safe-to-spend hero', () => {
  it('shows the headline from the API', async () => {
    renderSafeToSpend()

    expect(await screen.findByText('$3,670.00')).toBeInTheDocument()
  })

  it('shows the formula pill', async () => {
    renderSafeToSpend()

    expect(
      await screen.findByText('total cash − bills due − money in funds'),
    ).toBeInTheDocument()
  })
})

describe('Envelopes card', () => {
  it('titles the card with the budget month', async () => {
    renderSafeToSpend()

    expect(await screen.findByText('June envelopes')).toBeInTheDocument()
  })

  it('renders spent and left for an under-budget category', async () => {
    renderSafeToSpend()

    const rows = await screen.findAllByTestId('envelope-row')
    expect(rows).toHaveLength(4)
    expect(within(rows[0]).getByText('🛒 Groceries')).toBeInTheDocument()
    expect(within(rows[0]).getByText('$387.00 · $113.00 left')).toBeInTheDocument()
    const bar = within(rows[0]).getByTestId('envelope-bar')
    expect(bar).toHaveClass('bg-accent')
    expect(bar.style.width).toBe(`${(387 / 500) * 100}%`)
  })

  it('shows the overage in red when a category is over budget', async () => {
    renderSafeToSpend()

    const rows = await screen.findAllByTestId('envelope-row')
    const overage = within(rows[2]).getByText('$546.00 of $500.00 · $46.00 over')
    expect(overage).toHaveClass('text-red')
    const bar = within(rows[2]).getByTestId('envelope-bar')
    expect(bar).toHaveClass('bg-red')
    expect(bar.style.width).toBe('100%')
  })

  it('renders an empty bar when a category has no plan yet', async () => {
    renderSafeToSpend()

    const rows = await screen.findAllByTestId('envelope-row')
    expect(within(rows[3]).getByText('$0.00 · $0.00 left')).toBeInTheDocument()
    expect(within(rows[3]).getByTestId('envelope-bar').style.width).toBe('0%')
  })

  it('sums spent so far and projects an overspent envelope at its spend', async () => {
    renderSafeToSpend()

    await screen.findAllByTestId('envelope-row')
    const subtotals = screen.getByTestId('envelope-subtotals')
    expect(within(subtotals).getByText('$997.00 spent so far')).toBeInTheDocument()
    // Each envelope counts at the larger of its plan or its spend, so
    // Entertainment, $46 over, projects at its $546 — and spent so far
    // plus the $149.00 still reserved is the projection.
    expect(within(subtotals).getByText('$1,146.00 projected')).toBeInTheDocument()
  })

  it('draws a single rule between the last envelope and the subtotals', async () => {
    renderSafeToSpend()

    const rows = await screen.findAllByTestId('envelope-row')
    // last:border-b-0 only drops the last row's rule while that row is
    // the last child of its container — the subtotals' border-t is then
    // the one divider.
    expect(rows[rows.length - 1].matches(':last-child')).toBe(true)
    expect(screen.getByTestId('envelope-subtotals')).toHaveClass('border-t')
  })

  it('lists the most recently modified envelope first', async () => {
    stubApi({
      '/api/budget-month': withModified(BUDGET_MONTH, { 2: 1, 3: 2 }),
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()

    // Entertainment changed last, then Gas; the untouched two follow in
    // their settings order.
    await screen.findAllByTestId('envelope-row')
    expect(envelopeLabels()).toEqual([
      '🤪 Entertainment',
      '🛢️ Gas',
      '🛒 Groceries',
      '✈️ Travel',
    ])
  })

  it('keeps the settings order in the spending form', async () => {
    stubApi({
      '/api/budget-month': withModified(BUDGET_MONTH, { 2: 1, 3: 2 }),
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()

    const form = await screen.findByTestId('spending-form')
    const envelopes = within(form).getByRole('group', {
      name: 'Budget envelopes',
    })
    expect(
      within(envelopes)
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['🛒 Groceries', '🛢️ Gas', '🤪 Entertainment', '✈️ Travel'])
  })

  it("orders a paged month by that month's own changes", async () => {
    stubApi({
      '/api/budget-month': withModified(BUDGET_MONTH, { 3: 2 }),
      '/api/budget-month?month=2026-05': withModified(MAY_BUDGET_MONTH, {
        4: 5,
      }),
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findAllByTestId('envelope-row')

    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))

    await screen.findByText('May envelopes')
    expect(envelopeLabels()).toEqual([
      '✈️ Travel',
      '🛒 Groceries',
      '🛢️ Gas',
      '🤪 Entertainment',
    ])
  })
})

describe('Funds card', () => {
  it('shows the total parked in the header', async () => {
    renderSafeToSpend()

    expect(await screen.findByText('Money in funds')).toBeInTheDocument()
    expect(screen.getByText('$24,200.00')).toBeInTheDocument()
  })

  it('renders one row per active fund with its available balance', async () => {
    renderSafeToSpend()

    const rows = await screen.findAllByTestId('sts-fund-row')
    expect(rows).toHaveLength(3)
    expect(within(rows[0]).getByText('🚨 Emergency fund')).toBeInTheDocument()
    expect(within(rows[0]).getByText('$10,000.00')).toBeInTheDocument()
    // A fund without an emoji keeps its plain name.
    expect(within(rows[2]).getByText('Travel fund')).toBeInTheDocument()
    expect(within(rows[2]).getByText('$4,200.00')).toBeInTheDocument()
  })

  it('shows the monthly plan, blank when a fund has none', async () => {
    renderSafeToSpend()

    const rows = await screen.findAllByTestId('sts-fund-row')
    expect(within(rows[0]).getByText('$500.00 / mo')).toBeInTheDocument()
    expect(within(rows[2]).getByText('$300.00 / mo')).toBeInTheDocument()
    // The Bike fund has no monthly plan — no "/ mo" label at all.
    expect(within(rows[1]).queryByText(/\/ mo/)).not.toBeInTheDocument()
  })

  it("opens a fund's log on Funds & Goals", async () => {
    renderSafeToSpend()

    fireEvent.click(await screen.findByRole('link', { name: /Travel fund/ }))

    expect(await screen.findByTestId('funds-location')).toHaveTextContent(
      '?fund=3',
    )
  })
})

describe('Add a spending item', () => {
  it('offers the envelopes and funds as grouped paid-from sources', async () => {
    renderSafeToSpend()

    const form = await screen.findByTestId('spending-form')
    const select = within(form).getByLabelText('Paid from')
    const envelopes = within(select).getByRole('group', {
      name: 'Budget envelopes',
    })
    expect(
      within(envelopes)
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['🛒 Groceries', '🛢️ Gas', '🤪 Entertainment', '✈️ Travel'])
    const funds = within(select).getByRole('group', { name: 'Funds' })
    // A fund without an emoji keeps its plain name.
    expect(
      within(funds)
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['🚨 Emergency fund', '🚲 Bike fund', 'Travel fund'])
    // The old catch-all is gone — picking an envelope IS discretionary.
    expect(
      within(form).queryByRole('option', {
        name: 'June budget · discretionary',
      }),
    ).not.toBeInTheDocument()
  })

  it('posts the expense and refreshes the hero and envelopes', async () => {
    const routes: Record<string, unknown> = {
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 99 },
    }
    const fetchMock = stubApi(routes)
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '45' },
    })
    fireEvent.change(within(form).getByLabelText('Paid from'), {
      target: { value: 'cat:2' },
    })
    routes['/api/budget-month'] = {
      ...BUDGET_MONTH,
      total_spent: 1_575,
      safe_to_spend: 3_625,
    }
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    expect(await screen.findByText('$3,625.00')).toBeInTheDocument()
    expect(expenseBody(fetchMock)).toEqual({
      txn_date: todayIso(),
      budget_month: '2026-06',
      category_id: 2,
      amount: 45,
      funded_from: 'discretionary',
    })
    expect(within(form).getByLabelText('Amount')).toHaveValue('')
  })

  it('reveals the Cash Plus reminder and posts the fund id for fund spending', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 100 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    expect(
      within(form).queryByText(/Log a matching withdrawal/),
    ).not.toBeInTheDocument()

    fireEvent.change(within(form).getByLabelText('Paid from'), {
      target: { value: 'fund:2' },
    })

    expect(
      within(form).getByText(
        '↳ Log a matching withdrawal from Vanguard Cash Plus so the fund and cash draw down together.',
      ),
    ).toBeInTheDocument()

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '1,200' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    // No category_id: the fund itself says what the spend was for, and
    // the envelope math never counts fund-funded lines anyway.
    await waitFor(() => expect(expenseBody(fetchMock)).toBeDefined())
    expect(expenseBody(fetchMock)).toEqual({
      txn_date: todayIso(),
      budget_month: '2026-06',
      amount: 1200,
      funded_from: 'fund',
      fund_id: 2,
    })
  })

  it('refreshes the funds card after a spend draws a fund down', async () => {
    const routes: Record<string, unknown> = {
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 101 },
    }
    stubApi(routes)
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    fireEvent.change(within(form).getByLabelText('Paid from'), {
      target: { value: 'fund:1' },
    })
    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '1,200' },
    })
    // The server appends the drawdown, so the refetched list must land on
    // the funds card — a stale $10,000.00 would misstate what's spendable.
    routes['/api/funds'] = FUNDS.map((fund) =>
      fund.id === 1 ? { ...fund, balance: 8_800 } : fund,
    )
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    expect(await screen.findByText('$8,800.00')).toBeInTheDocument()
  })

  it('does not post when the amount is empty', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    expect(expenseBody(fetchMock)).toBeUndefined()
  })

  it('posts the note alongside the expense', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 102 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '180' },
    })
    fireEvent.change(within(form).getByLabelText('Note'), {
      target: { value: 'Anniversary dinner' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    await waitFor(() => expect(expenseBody(fetchMock)).toBeDefined())
    expect(expenseBody(fetchMock)).toEqual({
      txn_date: todayIso(),
      budget_month: '2026-06',
      category_id: 1,
      amount: 180,
      funded_from: 'discretionary',
      note: 'Anniversary dinner',
    })
    expect(within(form).getByLabelText('Note')).toHaveValue('')
  })

  it('omits a whitespace-only note from the payload', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 103 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '45' },
    })
    fireEvent.change(within(form).getByLabelText('Note'), {
      target: { value: '   ' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    await waitFor(() => expect(expenseBody(fetchMock)).toBeDefined())
    expect(expenseBody(fetchMock)).toEqual({
      txn_date: todayIso(),
      budget_month: '2026-06',
      category_id: 1,
      amount: 45,
      funded_from: 'discretionary',
    })
  })

  it('posts pending when the checkbox is ticked, then resets it', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 104 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '62' },
    })
    fireEvent.click(within(form).getByLabelText('Pending'))
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    await waitFor(() => expect(expenseBody(fetchMock)).toBeDefined())
    expect(expenseBody(fetchMock)).toMatchObject({ pending: true })
    expect(within(form).getByLabelText('Pending')).not.toBeChecked()
  })

  it('omits pending when the checkbox is left unticked', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 105 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('spending-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '62' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    await waitFor(() => expect(expenseBody(fetchMock)).toBeDefined())
    expect(expenseBody(fetchMock)).not.toHaveProperty('pending')
  })
})

describe('Add an income item', () => {
  it('titles the form as income, freeing funding for fund entries', async () => {
    renderSafeToSpend()

    const form = await screen.findByTestId('income-form')
    expect(within(form).getByText('Add an income item')).toBeInTheDocument()
  })

  it('offers the viewed month and the next two as the funds month', async () => {
    renderSafeToSpend()

    const form = await screen.findByTestId('income-form')
    const select = within(form).getByLabelText('Funds month')
    const options = within(select).getAllByRole('option')
    expect(
      options.map((option) => ({
        value: (option as HTMLOptionElement).value,
        label: option.textContent,
      })),
    ).toEqual([
      { value: '2026-06', label: 'Jun 2026' },
      { value: '2026-07', label: 'Jul 2026' },
      { value: '2026-08', label: 'Aug 2026' },
    ])
  })

  it('posts the income tagged to the selected month and refreshes the hero', async () => {
    const routes: Record<string, unknown> = {
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 5 },
    }
    const fetchMock = stubApi(routes)
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '2,400' },
    })
    fireEvent.change(within(form).getByLabelText('Funds month'), {
      target: { value: '2026-07' },
    })
    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'your-paycheck' },
    })
    routes['/api/budget-month'] = {
      ...BUDGET_MONTH,
      baseline: 7_600,
      safe_to_spend: 6_070,
    }
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    expect(await screen.findByText('$6,070.00')).toBeInTheDocument()
    expect(postBody(fetchMock, '/api/income')).toEqual({
      txn_date: todayIso(),
      budget_month: '2026-07',
      source: 'paycheck',
      amount: 2400,
      source_label: 'You paycheck',
    })
    expect(within(form).getByLabelText('Amount')).toHaveValue('')
  })

  it('prefills the source title from the selected option', async () => {
    renderSafeToSpend()

    const form = await screen.findByTestId('income-form')
    expect(within(form).getByLabelText('Source title')).toHaveValue(
      'Spouse paycheck',
    )

    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'eth-harvest' },
    })

    expect(within(form).getByLabelText('Source title')).toHaveValue(
      'ETH harvest',
    )
  })

  it('posts an edited source title and a note', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 6 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '350' },
    })
    fireEvent.change(within(form).getByLabelText('Source title'), {
      target: { value: 'Freelance invoice' },
    })
    fireEvent.change(within(form).getByLabelText('Note'), {
      target: { value: 'June retainer' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() =>
      expect(postBody(fetchMock, '/api/income')).toBeDefined(),
    )
    expect(postBody(fetchMock, '/api/income')).toEqual({
      txn_date: todayIso(),
      budget_month: '2026-06',
      source: 'paycheck',
      amount: 350,
      source_label: 'Freelance invoice',
      note: 'June retainer',
    })
    expect(within(form).getByLabelText('Note')).toHaveValue('')
  })

  it('omits a blank source title and note from the payload', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 7 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '100' },
    })
    fireEvent.change(within(form).getByLabelText('Source title'), {
      target: { value: '   ' },
    })
    fireEvent.change(within(form).getByLabelText('Note'), {
      target: { value: '  ' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() =>
      expect(postBody(fetchMock, '/api/income')).toBeDefined(),
    )
    expect(postBody(fetchMock, '/api/income')).toEqual({
      txn_date: todayIso(),
      budget_month: '2026-06',
      source: 'paycheck',
      amount: 100,
    })
  })

  it('posts pending when the checkbox is ticked, then resets it', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 6 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '120' },
    })
    fireEvent.click(within(form).getByLabelText('Pending'))
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() => expect(postBody(fetchMock, '/api/income')).toBeDefined())
    expect(postBody(fetchMock, '/api/income')).toMatchObject({ pending: true })
    expect(within(form).getByLabelText('Pending')).not.toBeChecked()
  })

  it('omits pending when the checkbox is left unticked', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 7 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '120' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() => expect(postBody(fetchMock, '/api/income')).toBeDefined())
    expect(postBody(fetchMock, '/api/income')).not.toHaveProperty('pending')
  })

  it('reveals the Draw-from funds only for a transfer-in source', async () => {
    renderSafeToSpend()

    // Paychecks, dividends, staking and interest never come out of a
    // fund, so the default form keeps its shape.
    const form = await screen.findByTestId('income-form')
    expect(within(form).queryByLabelText('Draw from')).not.toBeInTheDocument()

    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'brokerage-withdrawal' },
    })

    const select = within(form).getByLabelText('Draw from')
    const options = within(select).getAllByRole('option')
    expect(
      options.map((option) => ({
        value: (option as HTMLOptionElement).value,
        label: option.textContent,
      })),
    ).toEqual([
      { value: '', label: 'Not from a fund' },
      { value: '1', label: '🚨 Emergency fund' },
      { value: '2', label: '🚲 Bike fund' },
      { value: '3', label: 'Travel fund' },
    ])
  })

  it('posts the drawn fund and shows the hint when one is picked', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 8 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '5,200' },
    })
    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'brokerage-withdrawal' },
    })
    fireEvent.change(within(form).getByLabelText('Draw from'), {
      target: { value: '3' },
    })
    expect(
      within(form).getByText(
        '↳ Lowers Travel fund by this amount as the month is funded — no separate balance correction needed.',
      ),
    ).toBeInTheDocument()
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() => expect(postBody(fetchMock, '/api/income')).toBeDefined())
    expect(postBody(fetchMock, '/api/income')).toMatchObject({
      source: 'transfer_in',
      drawn_from_fund_id: 3,
    })
  })

  it('resets and omits the draw when the source leaves transfer-in', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 9 },
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'brokerage-withdrawal' },
    })
    fireEvent.change(within(form).getByLabelText('Draw from'), {
      target: { value: '3' },
    })
    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'spouse-paycheck' },
    })
    expect(within(form).queryByLabelText('Draw from')).not.toBeInTheDocument()

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '120' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() => expect(postBody(fetchMock, '/api/income')).toBeDefined())
    expect(postBody(fetchMock, '/api/income')).not.toHaveProperty(
      'drawn_from_fund_id',
    )
  })

  it('refreshes the funds card after a drawn income lowers a fund', async () => {
    const routes: Record<string, unknown> = {
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 10 },
    }
    stubApi(routes)
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '1,200' },
    })
    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'brokerage-withdrawal' },
    })
    fireEvent.change(within(form).getByLabelText('Draw from'), {
      target: { value: '1' },
    })
    // The server appends the draw, so the refetched list must land on the
    // funds card — a stale $10,000.00 would overstate the fund's runway.
    routes['/api/funds'] = FUNDS.map((fund) =>
      fund.id === 1 ? { ...fund, balance: 8_800 } : fund,
    )
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    expect(await screen.findByText('$8,800.00')).toBeInTheDocument()
  })

  it('maps every source option onto the API source values', async () => {
    renderSafeToSpend()

    const form = await screen.findByTestId('income-form')
    const select = within(form).getByLabelText('Source')
    expect(
      within(select)
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual([
      '💵 Spouse paycheck',
      '💵 Your paycheck',
      '🏦 Brokerage withdrawal',
      'Ξ ETH harvest',
      '🏠 Cash Plus transfer',
    ])
  })

  it('explains the rollover behavior', async () => {
    // The note must describe the real model — leftover is assigned to
    // funds, or explicitly rolled into funding via an income row — not
    // the automatic roll-forward the system doesn't have.
    renderSafeToSpend()

    const form = await screen.findByTestId('income-form')
    expect(within(form).getByText('Rollover')).toBeInTheDocument()
    expect(
      within(form).getByText(/doesn't move on its own/),
    ).toBeInTheDocument()
    expect(
      within(form).getByText(/assign last month's leftover to a fund/),
    ).toBeInTheDocument()
  })

  it('does not post when the amount is empty', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    const form = await screen.findByTestId('income-form')

    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    expect(postBody(fetchMock, '/api/income')).toBeUndefined()
  })
})

describe('Month pager', () => {
  it('steps the whole view back a month', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findByText('June envelopes')

    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))

    // The selected month drives everything: the hero, the envelopes card,
    // and the pager's own label.
    expect(await screen.findByText('May envelopes')).toBeInTheDocument()
    expect(screen.getByText('$1,000.00')).toBeInTheDocument()
    expect(screen.getByTestId('month-pager-label')).toHaveTextContent(
      'May 2026',
    )
    expect(
      fetchMock.mock.calls.some(
        ([input]) => input === '/api/budget-month?month=2026-05',
      ),
    ).toBe(true)
  })

  it('steps the whole view forward a month', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-07': {
        ...BUDGET_MONTH,
        month: '2026-07',
        safe_to_spend: 5_800,
      },
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findByText('June envelopes')

    fireEvent.click(screen.getByRole('button', { name: 'Next month' }))

    expect(await screen.findByText('July envelopes')).toBeInTheDocument()
    expect(screen.getByText('$5,800.00')).toBeInTheDocument()
    expect(
      fetchMock.mock.calls.some(
        ([input]) => input === '/api/budget-month?month=2026-07',
      ),
    ).toBe(true)
  })

  it('clears the envelope filter when paging', async () => {
    stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    const rows = await screen.findAllByTestId('envelope-row')
    fireEvent.click(rows[0])
    expect(
      await screen.findByTestId('activity-filter-chip'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))

    // An old month may not carry the filtered envelope at all, so paging
    // starts the month unfiltered.
    await screen.findByText('May envelopes')
    expect(
      screen.queryByTestId('activity-filter-chip'),
    ).not.toBeInTheDocument()
  })
})

describe('Single-month Activity card', () => {
  it('offers no month paging of its own — the view pager owns it', async () => {
    stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    const feed = await screen.findByTestId('sts-activity')

    // One navigation model for the month concept: no feed buttons.
    expect(
      within(feed).queryByRole('button', { name: /2026/ }),
    ).not.toBeInTheDocument()

    // After paging, only the viewed month's section renders.
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    await screen.findByText('May envelopes')
    expect(within(feed).getByText('May 2026')).toBeInTheDocument()
    expect(within(feed).queryByText('June 2026')).not.toBeInTheDocument()
  })
})

describe('Spending posts to the viewed month', () => {
  it('tags a spending post to the month on screen', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 99 },
    })
    renderSafeToSpend()
    await screen.findByText('June envelopes')
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    await screen.findByText('May envelopes')

    const form = screen.getByTestId('spending-form')
    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '12' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add spending row' }),
    )

    await waitFor(() => expect(expenseBody(fetchMock)).toBeDefined())
    expect(expenseBody(fetchMock).budget_month).toBe('2026-05')
  })

  it('hints the posting month only while paged off the current month', async () => {
    stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findByText('June envelopes')
    // On the month the view opened to, the form needs no reminder.
    expect(screen.queryByText('Posts to June 2026')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))

    await screen.findByText('May envelopes')
    expect(screen.getByText('Posts to May 2026')).toBeInTheDocument()
  })
})

describe('Income months derived from the viewed month', () => {
  it('offers the viewed month and the next two after paging', async () => {
    stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findByText('June envelopes')
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    await screen.findByText('May envelopes')

    const form = screen.getByTestId('income-form')
    const select = within(form).getByLabelText('Funds month')
    const options = within(select).getAllByRole('option')
    expect(
      options.map((option) => (option as HTMLOptionElement).value),
    ).toEqual(['2026-05', '2026-06', '2026-07'])
    // The default is the month on screen — the prepay window slides with
    // the pager.
    expect(select).toHaveValue('2026-05')
  })

  it('tags an income post to the viewed month by default', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 7 },
    })
    renderSafeToSpend()
    await screen.findByText('June envelopes')
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    await screen.findByText('May envelopes')

    const form = screen.getByTestId('income-form')
    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '500' },
    })
    fireEvent.click(
      within(form).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() =>
      expect(postBody(fetchMock, '/api/income')).toBeDefined(),
    )
    expect(postBody(fetchMock, '/api/income').budget_month).toBe('2026-05')
  })
})

describe('Leftover line', () => {
  const LINE = 'May left $1,000.00 · $600.00 assigned · $400.00 unassigned'

  it("shows last month's leftover with assigned and unassigned in the hero", async () => {
    stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()

    const hero = await screen.findByTestId('sts-hero')
    expect(await within(hero).findByText(LINE)).toBeInTheDocument()
  })

  it('shows an over-assignment instead of hiding it', async () => {
    stubApi({
      '/api/budget-month': { ...BUDGET_MONTH, rollover_assigned: 1_050 },
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()

    expect(
      await screen.findByText(
        'May left $1,000.00 · $1,050.00 assigned · over-assigned $50.00',
      ),
    ).toBeInTheDocument()
  })

  it('renders no line once the leftover is fully assigned', async () => {
    stubApi({
      '/api/budget-month': { ...BUDGET_MONTH, rollover_assigned: 1_000 },
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()

    // The pager re-enables only after last month's read settles, so the
    // line's absence is the rule at work, not a read still in flight.
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Previous month' })).toBeEnabled(),
    )
    expect(screen.queryByTestId('leftover-line')).not.toBeInTheDocument()
  })

  it('renders no line when last month left nothing and nothing is assigned', async () => {
    stubApi({
      '/api/budget-month': { ...BUDGET_MONTH, rollover_assigned: 0 },
      '/api/budget-month?month=2026-05': {
        ...MAY_BUDGET_MONTH,
        safe_to_spend: 0,
      },
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()

    await screen.findByText('$3,670.00')
    await waitFor(() =>
      expect(screen.queryByTestId('leftover-line')).not.toBeInTheDocument(),
    )
  })

  it('hides while paged and never asks for the month before that one', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findByText(LINE)

    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))

    // The line answers the current month's question — what to do with the
    // remainder — so a past month's hero stands alone.
    await screen.findByText('May envelopes')
    expect(screen.queryByTestId('leftover-line')).not.toBeInTheDocument()
    expect(
      fetchMock.mock.calls.some(
        ([input]) => input === '/api/budget-month?month=2026-04',
      ),
    ).toBe(false)
  })

  it('refetches last month after an item edit', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
      'PUT /api/expenses/5': {},
    })
    renderSafeToSpend()
    await screen.findByText(LINE)
    const previousCalls = () =>
      fetchMock.mock.calls.filter(
        ([input]) => input === '/api/budget-month?month=2026-05',
      ).length
    expect(previousCalls()).toBe(1)

    const feed = await screen.findByTestId('sts-activity')
    fireEvent.click(within(feed).getAllByTestId('activity-row')[0])
    const form = await screen.findByTestId('expense-edit-form')
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    // An edit can move an expense into last month, changing what it left.
    await waitFor(() => expect(previousCalls()).toBe(2))
  })
})

describe('Free after envelopes line', () => {
  // Figures the fixture's own envelopes would not add up to ($149.00
  // reserved), so the line can only be reading the API's two fields.
  const FREE = {
    ...BUDGET_MONTH,
    envelopes_reserved: 300,
    free_after_envelopes: 1_700,
  }
  const LINE = '$1,700.00 free after envelopes · $300.00 still reserved'

  it('shows what is free and what is still reserved in the hero', async () => {
    stubApi({ '/api/budget-month': FREE, '/api/funds': FUNDS })
    renderSafeToSpend()

    const hero = await screen.findByTestId('sts-hero')
    const line = await within(hero).findByTestId('free-after-envelopes')
    expect(line).toHaveTextContent(LINE)
  })

  it('keeps the sign when the plans outrun safe-to-spend', async () => {
    stubApi({
      '/api/budget-month': {
        ...BUDGET_MONTH,
        envelopes_reserved: 500,
        free_after_envelopes: -200,
      },
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()

    expect(
      await screen.findByText(
        '-$200.00 free after envelopes · $500.00 still reserved',
      ),
    ).toBeInTheDocument()
  })

  it('hides while paged', async () => {
    // May carries the fields too, so the line's absence there is the
    // rule at work — a past month has nothing left to reserve.
    stubApi({
      '/api/budget-month': FREE,
      '/api/budget-month?month=2026-05': {
        ...MAY_BUDGET_MONTH,
        envelopes_reserved: 300,
        free_after_envelopes: 700,
      },
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findByText(LINE)

    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))

    await screen.findByText('May envelopes')
    expect(screen.queryByTestId('free-after-envelopes')).not.toBeInTheDocument()
  })
})

describe('Activity feed', () => {
  it('renders every item of the month in its own column', async () => {
    renderSafeToSpend()

    const view = await screen.findByTestId('view-safe-to-spend')
    const feed = screen.getByTestId('sts-activity')
    // A column of its own: a direct grid child, not stacked under the forms.
    expect(feed.parentElement).toBe(view)
    expect(within(feed).queryByTestId('income-form')).not.toBeInTheDocument()
    expect(within(feed).getByText('Activity')).toBeInTheDocument()
    // Uncapped: all four fixture items, the fund entry among them.
    expect(within(feed).getAllByTestId('activity-row')).toHaveLength(4)
    expect(within(feed).getByText('Funding · Jun 1')).toBeInTheDocument()
    expect(within(feed).getByText('June 2026')).toBeInTheDocument()
  })

})

describe('Responsive layout', () => {
  it('stacks into one column, widening to two and then three', async () => {
    renderSafeToSpend()
    await screen.findByText('$3,670.00')

    expect(screen.getByTestId('view-safe-to-spend')).toHaveClass(
      'grid-cols-1',
      'md:grid-cols-2',
      '3col:grid-cols-3',
    )
    expect(screen.getByTestId('month-pager')).toHaveClass(
      'md:col-span-2',
      '3col:col-span-3',
    )
  })

  it('gives the hero its own full-width row under the month pager', async () => {
    renderSafeToSpend()
    const view = await screen.findByTestId('view-safe-to-spend')

    const hero = screen.getByTestId('sts-hero')
    // A row of its own, directly under the pager — not the first card of
    // the envelopes column.
    expect(hero.parentElement).toBe(view)
    expect(screen.getByTestId('month-pager').nextElementSibling).toBe(hero)
    expect(hero).toHaveClass('md:col-span-2', '3col:col-span-3')
  })

  it('stacks the form field grids into one column on narrow screens', async () => {
    renderSafeToSpend()

    const spending = await screen.findByTestId('spending-form')
    expect(
      within(spending).getByLabelText('Amount').closest('.grid'),
    ).toHaveClass('grid-cols-1', 'sm:grid-cols-2')
    const income = screen.getByTestId('income-form')
    expect(
      within(income).getByLabelText('Amount').closest('.grid'),
    ).toHaveClass('grid-cols-1', 'sm:grid-cols-2')
  })

  it('scales the hero figure down on narrow screens', async () => {
    renderSafeToSpend()

    expect(await screen.findByText('$3,670.00')).toHaveClass(
      'text-4xl',
      'sm:text-[56px]',
    )
  })
})

describe('Activity item editing', () => {
  // The fixture feed: [expense id 5, expense id 3, fund id 9, income id 2].
  const feedRows = async () => {
    const feed = await screen.findByTestId('sts-activity')
    return within(feed).getAllByTestId('activity-row')
  }

  it('tapping an expense row opens a form pre-filled from the row', async () => {
    renderSafeToSpend()
    fireEvent.click((await feedRows())[0])

    const form = await screen.findByTestId('expense-edit-form')
    expect(within(form).getByLabelText('Amount')).toHaveValue('28.4')
    expect(within(form).getByLabelText('Paid from')).toHaveValue('cat:3')
    expect(within(form).getByLabelText('Budget month')).toHaveValue('2026-06')
    expect(within(form).getByLabelText('Date')).toHaveValue('2026-06-26')
    expect(within(form).getByLabelText('Note')).toHaveValue(
      'Poke — treat yourself',
    )
  })

  it('saving an edited expense PUTs the full body and refetches', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      'PUT /api/expenses/5': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[0])
    const form = await screen.findByTestId('expense-edit-form')
    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '42.75' },
    })
    const budgetCalls = () =>
      fetchMock.mock.calls.filter(([input]) =>
        String(input).startsWith('/api/budget-month'),
      ).length
    const fundsCalls = () =>
      fetchMock.mock.calls.filter(([input]) => String(input) === '/api/funds')
        .length
    const budgetBefore = budgetCalls()
    const fundsBefore = fundsCalls()
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [url, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(url).toBe('/api/expenses/5')
    expect(JSON.parse(init?.body as string)).toEqual({
      txn_date: '2026-06-26',
      budget_month: '2026-06',
      category_id: 3,
      amount: 42.75,
      funded_from: 'discretionary',
      note: 'Poke — treat yourself',
    })
    // The hero, envelopes, funds card, and feed all refetch after a save.
    await waitFor(() => expect(budgetCalls()).toBeGreaterThan(budgetBefore))
    expect(fundsCalls()).toBeGreaterThan(fundsBefore)
    await waitFor(() =>
      expect(
        screen.queryByTestId('expense-edit-form'),
      ).not.toBeInTheDocument(),
    )
  })

  it('prefills a pending row checked and clears the flag on save', async () => {
    // Unticking Pending and saving PUTs a body without the key — the
    // server's full replace defaults it false, and the row drops its ⚠️.
    const pendingFeed = {
      ...BUDGET_MONTH,
      activity: BUDGET_MONTH.activity.map((item) =>
        item.id === 5 ? { ...item, pending: true } : item,
      ),
    }
    const fetchMock = stubApi({
      '/api/budget-month': pendingFeed,
      '/api/funds': FUNDS,
      'PUT /api/expenses/5': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[0])
    const form = await screen.findByTestId('expense-edit-form')
    expect(within(form).getByLabelText('Pending')).toBeChecked()
    fireEvent.click(within(form).getByLabelText('Pending'))
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(JSON.parse(init?.body as string)).not.toHaveProperty('pending')
  })

  it('saves a newly ticked pending flag', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      'PUT /api/expenses/5': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[0])
    const form = await screen.findByTestId('expense-edit-form')
    expect(within(form).getByLabelText('Pending')).not.toBeChecked()
    fireEvent.click(within(form).getByLabelText('Pending'))
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(JSON.parse(init?.body as string)).toMatchObject({ pending: true })
  })

  it('cancel closes the form without a request', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[0])
    const form = await screen.findByTestId('expense-edit-form')
    fireEvent.click(within(form).getByRole('button', { name: 'Cancel' }))

    expect(screen.queryByTestId('expense-edit-form')).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT')).toBe(
      false,
    )
  })

  it('fund rows offer no edit affordance', async () => {
    renderSafeToSpend()
    fireEvent.click((await feedRows())[2])

    expect(screen.queryByTestId('expense-edit-form')).not.toBeInTheDocument()
    expect(screen.queryByTestId('income-edit-form')).not.toBeInTheDocument()
  })
})

describe('Income item editing', () => {
  const feedRows = async () => {
    const feed = await screen.findByTestId('sts-activity')
    return within(feed).getAllByTestId('activity-row')
  }

  it('tapping an income row opens a form pre-filled from the row', async () => {
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])

    const form = await screen.findByTestId('income-edit-form')
    expect(within(form).getByLabelText('Amount')).toHaveValue('2400')
    expect(within(form).getByLabelText('Funds month')).toHaveValue('2026-06')
    expect(within(form).getByLabelText('Source')).toHaveValue('spouse-paycheck')
    expect(within(form).getByLabelText('Source title')).toHaveValue(
      'Spouse paycheck',
    )
    expect(within(form).getByLabelText('Date')).toHaveValue('2026-05-27')
    expect(within(form).getByLabelText('Note')).toHaveValue('')
  })

  it('switching the source re-prefills the title like the create form', async () => {
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])

    const form = await screen.findByTestId('income-edit-form')
    fireEvent.change(within(form).getByLabelText('Source'), {
      target: { value: 'eth-harvest' },
    })
    expect(within(form).getByLabelText('Source title')).toHaveValue(
      'ETH harvest',
    )
  })

  it('saving an edited income PUTs the full body and refetches', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      'PUT /api/income/2': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])
    const form = await screen.findByTestId('income-edit-form')
    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '2500' },
    })
    const budgetCalls = () =>
      fetchMock.mock.calls.filter(([input]) =>
        String(input).startsWith('/api/budget-month'),
      ).length
    const budgetBefore = budgetCalls()
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [url, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(url).toBe('/api/income/2')
    expect(JSON.parse(init?.body as string)).toEqual({
      txn_date: '2026-05-27',
      budget_month: '2026-06',
      source: 'paycheck',
      amount: 2500,
      source_label: 'Spouse paycheck',
    })
    await waitFor(() => expect(budgetCalls()).toBeGreaterThan(budgetBefore))
    await waitFor(() =>
      expect(screen.queryByTestId('income-edit-form')).not.toBeInTheDocument(),
    )
  })

  it('prefills a pending row checked and clears the flag on save', async () => {
    const pendingFeed = {
      ...BUDGET_MONTH,
      activity: BUDGET_MONTH.activity.map((item) =>
        item.id === 2 && item.type === 'income'
          ? { ...item, pending: true }
          : item,
      ),
    }
    const fetchMock = stubApi({
      '/api/budget-month': pendingFeed,
      '/api/funds': FUNDS,
      'PUT /api/income/2': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])
    const form = await screen.findByTestId('income-edit-form')
    expect(within(form).getByLabelText('Pending')).toBeChecked()
    fireEvent.click(within(form).getByLabelText('Pending'))
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(JSON.parse(init?.body as string)).not.toHaveProperty('pending')
  })

  it('saves a newly ticked pending flag', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      'PUT /api/income/2': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])
    const form = await screen.findByTestId('income-edit-form')
    expect(within(form).getByLabelText('Pending')).not.toBeChecked()
    fireEvent.click(within(form).getByLabelText('Pending'))
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(JSON.parse(init?.body as string)).toMatchObject({ pending: true })
  })

  // The Spouse-paycheck income row recast as a fund-drawn transfer, the
  // way the feed serves one: the drawn fund rides in fund_id.
  const drawnFeed = {
    ...BUDGET_MONTH,
    activity: BUDGET_MONTH.activity.map((item) =>
      item.id === 2 && item.type === 'income'
        ? {
            ...item,
            source: 'transfer_in',
            source_label: 'Brokerage withdrawal',
            fund_id: 1,
          }
        : item,
    ),
  }

  it('prefills the Draw-from select from the drawn row', async () => {
    stubApi({ '/api/budget-month': drawnFeed, '/api/funds': FUNDS })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])

    const form = await screen.findByTestId('income-edit-form')
    expect(within(form).getByLabelText('Draw from')).toHaveValue('1')
  })

  it('keeps the draw on a save that leaves the select untouched', async () => {
    // The PUT is a full replace: a form blind to the draw would silently
    // reverse it on every unrelated edit.
    const fetchMock = stubApi({
      '/api/budget-month': drawnFeed,
      '/api/funds': FUNDS,
      'PUT /api/income/2': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])
    const form = await screen.findByTestId('income-edit-form')
    fireEvent.change(within(form).getByLabelText('Amount'), {
      target: { value: '2500' },
    })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(JSON.parse(init?.body as string)).toMatchObject({
      source: 'transfer_in',
      drawn_from_fund_id: 1,
    })
  })

  it('clearing the Draw-from select omits the fund, reversing the draw', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': drawnFeed,
      '/api/funds': FUNDS,
      'PUT /api/income/2': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])
    const form = await screen.findByTestId('income-edit-form')
    fireEvent.change(within(form).getByLabelText('Draw from'), {
      target: { value: '' },
    })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => init?.method === 'PUT'),
      ).toBe(true),
    )
    const [, init] = fetchMock.mock.calls.find(
      ([, callInit]) => callInit?.method === 'PUT',
    )!
    expect(JSON.parse(init?.body as string)).not.toHaveProperty(
      'drawn_from_fund_id',
    )
  })
})

describe('Item delete', () => {
  const feedRows = async () => {
    const feed = await screen.findByTestId('sts-activity')
    return within(feed).getAllByTestId('activity-row')
  }
  const deleteCalls = (fetchMock: ReturnType<typeof stubApi>) =>
    fetchMock.mock.calls.filter(([, init]) => init?.method === 'DELETE')

  it('arms on the first tap and deletes the expense on the second', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      'DELETE /api/expenses/5': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[0])
    const form = await screen.findByTestId('expense-edit-form')
    fireEvent.click(within(form).getByRole('button', { name: 'Delete' }))

    // Armed, not deleted: the destructive tap must be a deliberate pair.
    expect(deleteCalls(fetchMock)).toHaveLength(0)
    const budgetCalls = () =>
      fetchMock.mock.calls.filter(([input]) =>
        String(input).startsWith('/api/budget-month'),
      ).length
    const budgetBefore = budgetCalls()
    fireEvent.click(
      within(form).getByRole('button', { name: 'Tap again to delete' }),
    )

    await waitFor(() => expect(deleteCalls(fetchMock)).toHaveLength(1))
    expect(String(deleteCalls(fetchMock)[0][0])).toBe('/api/expenses/5')
    await waitFor(() => expect(budgetCalls()).toBeGreaterThan(budgetBefore))
    await waitFor(() =>
      expect(
        screen.queryByTestId('expense-edit-form'),
      ).not.toBeInTheDocument(),
    )
  })

  it('deletes an income row the same way', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      'DELETE /api/income/2': {},
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[3])
    const form = await screen.findByTestId('income-edit-form')
    fireEvent.click(within(form).getByRole('button', { name: 'Delete' }))
    fireEvent.click(
      within(form).getByRole('button', { name: 'Tap again to delete' }),
    )

    await waitFor(() => expect(deleteCalls(fetchMock)).toHaveLength(1))
    expect(String(deleteCalls(fetchMock)[0][0])).toBe('/api/income/2')
  })

  it('reopening the form disarms an armed delete', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    fireEvent.click((await feedRows())[0])
    const form = await screen.findByTestId('expense-edit-form')
    fireEvent.click(within(form).getByRole('button', { name: 'Delete' }))
    fireEvent.click(within(form).getByRole('button', { name: 'Cancel' }))

    expect(screen.queryByTestId('expense-edit-form')).not.toBeInTheDocument()
    fireEvent.click((await feedRows())[0])
    const reopened = await screen.findByTestId('expense-edit-form')
    expect(
      within(reopened).getByRole('button', { name: 'Delete' }),
    ).toBeInTheDocument()
    expect(deleteCalls(fetchMock)).toHaveLength(0)
  })
})

describe('Envelope activity filter', () => {
  it('filters the feed to the tapped envelope', async () => {
    renderSafeToSpend()

    const feed = await screen.findByTestId('sts-activity')
    const groceries = screen.getAllByTestId('envelope-row')[0]
    fireEvent.click(groceries)

    // The tapped row reads as selected, and the feed keeps only the
    // envelope's own expenses — the Entertainment expense, the fund entry,
    // and the income row all drop out.
    expect(groceries).toHaveAttribute('aria-pressed', 'true')
    const rows = within(feed).getAllByTestId('activity-row')
    expect(rows).toHaveLength(1)
    expect(within(rows[0]).getByText('Groceries · Jun 10')).toBeInTheDocument()
  })

  it('shows a filter-aware empty state for an envelope with no activity', async () => {
    renderSafeToSpend()

    const feed = await screen.findByTestId('sts-activity')
    // Travel has a row in the envelopes card but no expenses in the feed.
    fireEvent.click(screen.getAllByTestId('envelope-row')[3])

    expect(within(feed).queryAllByTestId('activity-row')).toHaveLength(0)
    expect(
      within(feed).getByText('No ✈️ Travel activity this month.'),
    ).toBeInTheDocument()
  })

  it('shows a chip in the Activity header that clears the filter', async () => {
    renderSafeToSpend()

    const feed = await screen.findByTestId('sts-activity')
    const groceries = screen.getAllByTestId('envelope-row')[0]
    fireEvent.click(groceries)

    const chip = within(feed).getByTestId('activity-filter-chip')
    expect(chip).toHaveTextContent('Filtering: 🛒 Groceries ✕')
    fireEvent.click(chip)

    // Cleared: the chip goes away, the full feed returns, and the
    // envelope row reads unselected again.
    expect(
      within(feed).queryByTestId('activity-filter-chip'),
    ).not.toBeInTheDocument()
    expect(within(feed).getAllByTestId('activity-row')).toHaveLength(4)
    expect(groceries).toHaveAttribute('aria-pressed', 'false')
  })

  it('toggles the filter off when the selected envelope is tapped again', async () => {
    renderSafeToSpend()

    const feed = await screen.findByTestId('sts-activity')
    const groceries = screen.getAllByTestId('envelope-row')[0]
    fireEvent.click(groceries)
    fireEvent.click(groceries)

    expect(groceries).toHaveAttribute('aria-pressed', 'false')
    expect(
      within(feed).queryByTestId('activity-filter-chip'),
    ).not.toBeInTheDocument()
    expect(within(feed).getAllByTestId('activity-row')).toHaveLength(4)
  })

  it('replaces the filter when a different envelope is tapped', async () => {
    renderSafeToSpend()

    const feed = await screen.findByTestId('sts-activity')
    const rows = screen.getAllByTestId('envelope-row')
    fireEvent.click(rows[0])
    fireEvent.click(rows[2])

    // Entertainment replaces Groceries — one filter at a time.
    expect(rows[0]).toHaveAttribute('aria-pressed', 'false')
    expect(rows[2]).toHaveAttribute('aria-pressed', 'true')
    const visible = within(feed).getAllByTestId('activity-row')
    expect(visible).toHaveLength(1)
    expect(
      within(visible[0]).getByText('Entertainment · Jun 26'),
    ).toBeInTheDocument()
    expect(within(feed).getByTestId('activity-filter-chip')).toHaveTextContent(
      'Filtering: 🤪 Entertainment ✕',
    )
  })
})

describe('Inline add-forms at three columns', () => {
  it('keeps both forms in the third column with no floating button', async () => {
    stubMatchMedia(true)
    renderSafeToSpend()

    expect(await screen.findByTestId('spending-form')).toBeInTheDocument()
    expect(screen.getByTestId('income-form')).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Add' }),
    ).not.toBeInTheDocument()
  })
})

describe('Floating add below three columns', () => {
  beforeEach(() => {
    stubMatchMedia(false)
  })

  const openPanel = async (choice: 'Add spending' | 'Add income') => {
    fireEvent.click(await screen.findByRole('button', { name: 'Add' }))
    fireEvent.click(screen.getByRole('button', { name: choice }))
    return screen.getByRole('dialog', { name: choice })
  }

  it('takes both forms out of the grid behind a floating button', async () => {
    renderSafeToSpend()

    const add = await screen.findByRole('button', { name: 'Add' })
    expect(add).toHaveClass('fixed', 'min-h-[44px]', 'min-w-[44px]')
    expect(screen.queryByTestId('spending-form')).not.toBeInTheDocument()
    expect(screen.queryByTestId('income-form')).not.toBeInTheDocument()
  })

  it('opens a menu offering spending and income', async () => {
    renderSafeToSpend()

    const add = await screen.findByRole('button', { name: 'Add' })
    expect(add).toHaveAttribute('aria-expanded', 'false')
    fireEvent.click(add)

    expect(add).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('button', { name: 'Add spending' })).toHaveClass(
      'min-h-[44px]',
    )
    expect(screen.getByRole('button', { name: 'Add income' })).toHaveClass(
      'min-h-[44px]',
    )
  })

  it('opens the spending form in a panel', async () => {
    renderSafeToSpend()

    const panel = await openPanel('Add spending')

    expect(within(panel).getByTestId('spending-form')).toBeInTheDocument()
    expect(screen.queryByTestId('income-form')).not.toBeInTheDocument()
    // The menu gives way to the panel.
    expect(
      screen.queryByRole('button', { name: 'Add income' }),
    ).not.toBeInTheDocument()
  })

  it('opens the income form in a panel', async () => {
    renderSafeToSpend()

    const panel = await openPanel('Add income')

    expect(within(panel).getByTestId('income-form')).toBeInTheDocument()
    expect(screen.queryByTestId('spending-form')).not.toBeInTheDocument()
  })

  it('docks as a bottom sheet on phones and a right-hand panel from md up', async () => {
    renderSafeToSpend()

    const panel = await openPanel('Add spending')

    expect(panel).toHaveClass(
      'fixed',
      'inset-x-0',
      'bottom-0',
      'md:inset-x-auto',
      'md:right-4',
      'md:bottom-4',
      'md:w-[420px]',
    )
  })

  it('leaves the page usable behind the open panel', async () => {
    renderSafeToSpend()
    const panel = await openPanel('Add spending')

    // Non-modal: no backdrop swallows the tap, so an Activity row still
    // opens its edit form while the panel stays put.
    const feed = screen.getByTestId('sts-activity')
    fireEvent.click(within(feed).getAllByTestId('activity-row')[0])

    expect(await screen.findByTestId('expense-edit-form')).toBeInTheDocument()
    expect(panel).toBeInTheDocument()
  })

  it('carries the past-month hint into the panel', async () => {
    stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/budget-month?month=2026-05': MAY_BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    await screen.findByText('June envelopes')
    fireEvent.click(screen.getByRole('button', { name: 'Previous month' }))
    await screen.findByText('May envelopes')

    const panel = await openPanel('Add spending')

    expect(within(panel).getByText('Posts to May 2026')).toBeInTheDocument()
  })
})

describe('Closing the floating panel', () => {
  beforeEach(() => {
    stubMatchMedia(false)
  })

  const openPanel = async (choice: 'Add spending' | 'Add income') => {
    fireEvent.click(await screen.findByRole('button', { name: 'Add' }))
    fireEvent.click(screen.getByRole('button', { name: choice }))
    return screen.getByRole('dialog', { name: choice })
  }

  it('closes on the ✕ button', async () => {
    renderSafeToSpend()
    const panel = await openPanel('Add spending')

    const close = within(panel).getByRole('button', { name: 'Close' })
    expect(close).toHaveClass('min-h-[44px]', 'min-w-[44px]')
    fireEvent.click(close)

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add' })).toBeInTheDocument()
  })

  it('closes on Esc', async () => {
    renderSafeToSpend()
    await openPanel('Add income')

    fireEvent.keyDown(document, { key: 'Escape' })

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('discards a half-filled form, so reopening starts blank', async () => {
    renderSafeToSpend()
    const panel = await openPanel('Add spending')
    fireEvent.change(within(panel).getByLabelText('Amount'), {
      target: { value: '45' },
    })
    fireEvent.change(within(panel).getByLabelText('Note'), {
      target: { value: 'half-typed' },
    })

    fireEvent.click(within(panel).getByRole('button', { name: 'Close' }))
    const reopened = await openPanel('Add spending')

    expect(within(reopened).getByLabelText('Amount')).toHaveValue('')
    expect(within(reopened).getByLabelText('Note')).toHaveValue('')
  })

  it('closes after a successful spending add', async () => {
    const routes: Record<string, unknown> = {
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/expenses': { id: 99 },
    }
    const fetchMock = stubApi(routes)
    renderSafeToSpend()
    const panel = await openPanel('Add spending')

    fireEvent.change(within(panel).getByLabelText('Amount'), {
      target: { value: '45' },
    })
    routes['/api/budget-month'] = {
      ...BUDGET_MONTH,
      total_spent: 1_575,
      safe_to_spend: 3_625,
    }
    fireEvent.click(
      within(panel).getByRole('button', { name: '+ Add spending row' }),
    )

    expect(await screen.findByText('$3,625.00')).toBeInTheDocument()
    expect(expenseBody(fetchMock)).toMatchObject({ amount: 45 })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('closes after a successful income add', async () => {
    const routes: Record<string, unknown> = {
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
      '/api/income': { id: 5 },
    }
    const fetchMock = stubApi(routes)
    renderSafeToSpend()
    const panel = await openPanel('Add income')

    fireEvent.change(within(panel).getByLabelText('Amount'), {
      target: { value: '2,400' },
    })
    fireEvent.click(
      within(panel).getByRole('button', { name: '+ Add income row' }),
    )

    await waitFor(() =>
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument(),
    )
    expect(postBody(fetchMock, '/api/income')).toMatchObject({ amount: 2400 })
  })

  it('stays open when the add posts nothing', async () => {
    const fetchMock = stubApi({
      '/api/budget-month': BUDGET_MONTH,
      '/api/funds': FUNDS,
    })
    renderSafeToSpend()
    const panel = await openPanel('Add spending')

    fireEvent.click(
      within(panel).getByRole('button', { name: '+ Add spending row' }),
    )

    expect(expenseBody(fetchMock)).toBeUndefined()
    expect(screen.getByRole('dialog', { name: 'Add spending' })).toBe(panel)
  })
})

describe('Bottom sheet over the on-screen keyboard', () => {
  it('rides above the keyboard on phones', async () => {
    stubMatchMedia(false)
    const viewport = stubVisualViewport()
    renderSafeToSpend()
    fireEvent.click(await screen.findByRole('button', { name: 'Add' }))
    fireEvent.click(screen.getByRole('button', { name: 'Add spending' }))
    const sheet = screen.getByRole('dialog', { name: 'Add spending' })

    act(() => viewport.set({ height: 368 }))

    expect(sheet.style.bottom).toBe('400px')
    expect(sheet.style.maxHeight).toBe('368px')
  })
})
