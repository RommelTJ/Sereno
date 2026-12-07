import { fireEvent, render, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { BUDGET_YEAR } from '../test/fixtures.ts'
import { stubApi } from '../test/stubs.ts'
import BudgetReport from './BudgetReport.tsx'

describe('Budget report table', () => {
  it('renders one row per month with planned, actual, variance, and cumulative', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    expect(rows).toHaveLength(12)
    const march = rows[2]
    expect(within(march).getByText('Mar')).toBeInTheDocument()
    expect(within(march).getByText('$8,000.00')).toBeInTheDocument()
    expect(within(march).getByText('$7,000.00')).toBeInTheDocument()
    // +$500.00 shows twice: the month's variance and the running cumulative.
    expect(within(march).getAllByText('+$500.00')).toHaveLength(2)
  })

  it('splits actual into mandatory and discretionary', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    expect(screen.getByText('Mandatory')).toBeInTheDocument()
    expect(screen.getByText('Discretionary')).toBeInTheDocument()
    const march = rows[2]
    expect(within(march).getByText('$4,200.00')).toBeInTheDocument()
    expect(within(march).getByText('$2,800.00')).toBeInTheDocument()
  })

  it('shows the fund plan the variance counts', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    expect(screen.getByText('Fund plan')).toBeInTheDocument()
    // Planned 8,000 − actual 7,000 − fund plan 500 = the +500 variance,
    // checkable across the row.
    const march = rows[2]
    expect(within(march).getByText('$500.00')).toBeInTheDocument()
    expect(within(march).getAllByText('+$500.00')).toHaveLength(2)
  })

  it('places the fund plan between actual and the variance', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    const table = rows[0].closest('table') as HTMLTableElement
    const headers = within(table)
      .getAllByRole('columnheader')
      .map((header) => header.textContent)
    expect(headers).toEqual([
      'Month',
      'Planned',
      'Mandatory',
      'Discretionary',
      'Actual',
      'Fund plan',
      'Variance',
      'Cumulative',
    ])
  })

  it('keeps fund flows out of the plan vs. actual table', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    await screen.findAllByTestId('report-row')
    expect(screen.queryByText('To funds')).not.toBeInTheDocument()
  })

  it('colors an over-plan variance red and an under-plan one green', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    const april = rows[3]
    expect(within(april).getByText('-$700.00')).toHaveClass('text-red-text')
    expect(within(april).getByText('-$200.00')).toHaveClass('text-red-text')
    expect(within(rows[2]).getAllByText('+$500.00')[0]).toHaveClass('text-accent')
  })

  it('leaves months outside the data blank', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    expect(within(rows[0]).getByText('Jan')).toBeInTheDocument()
    expect(within(rows[0]).queryByText(/\$/)).not.toBeInTheDocument()
    expect(within(rows[11]).queryByText(/\$/)).not.toBeInTheDocument()
  })

  it('marks the in-progress month as provisional', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    expect(within(rows[6]).getByText(/in progress/)).toBeInTheDocument()
    const marked = rows.filter((row) => within(row).queryByText(/in progress/))
    expect(marked).toHaveLength(1)
  })

  it('stripes every other row, blank months included', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('report-row')
    // Feb is blank and Apr has data: the pattern follows position alone.
    expect(rows.map((row) => row.classList.contains('bg-stripe'))).toEqual(
      rows.map((_, index) => index % 2 === 1),
    )
    const table = rows[0].closest('table') as HTMLTableElement
    expect(within(table).getAllByRole('row')[0]).not.toHaveClass('bg-stripe')
  })
})

describe('Total spent', () => {
  it('shows total spending beside the plan for the same months', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    // Envelope spending plus what the funds paid for, through June —
    // July is still in progress.
    expect(await screen.findByTestId('report-total-spent')).toHaveTextContent(
      'Total spent through Jun: $31,650.00 · planned $32,000.00 (4 months)',
    )
  })

  it('reads as information, not as a second variance', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const total = await screen.findByTestId('report-total-spent')
    expect(total.querySelector('.text-red-text')).toBeNull()
    expect(total.querySelector('.text-accent')).toBeNull()
  })

  it('names a single month in the singular', async () => {
    const months = BUDGET_YEAR.months.filter(
      (row) => row.actual == null || row.month === '2025-03',
    )
    stubApi({ '/api/budget-year': { ...BUDGET_YEAR, months } })
    render(<BudgetReport />)

    expect(await screen.findByTestId('report-total-spent')).toHaveTextContent(
      'Total spent through Mar: $7,500.00 · planned $8,000.00 (1 month)',
    )
  })

  it('drops the planned total when a counted month has no plan', async () => {
    const months = BUDGET_YEAR.months.map((row) =>
      row.month === '2025-03' ? { ...row, planned: null, variance: null } : row,
    )
    stubApi({ '/api/budget-year': { ...BUDGET_YEAR, months } })
    render(<BudgetReport />)

    expect(await screen.findByTestId('report-total-spent')).toHaveTextContent(
      'Total spent through Jun: $31,650.00 (4 months)',
    )
  })

  it('is absent before any month has closed', async () => {
    const months = BUDGET_YEAR.months.filter(
      (row) => row.actual == null || row.provisional,
    )
    stubApi({ '/api/budget-year': { ...BUDGET_YEAR, months } })
    render(<BudgetReport />)

    await screen.findAllByTestId('report-row')
    expect(screen.queryByTestId('report-total-spent')).not.toBeInTheDocument()
  })
})

describe('Funds flow table', () => {
  it('renders one row per month with in, out, and net', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('funds-row')
    expect(rows).toHaveLength(12)
    expect(screen.getByText('In')).toBeInTheDocument()
    expect(screen.getByText('Out')).toBeInTheDocument()
    expect(screen.getByText('Net')).toBeInTheDocument()
    const march = rows[2]
    expect(within(march).getByText('Mar')).toBeInTheDocument()
    expect(within(march).getByText('$800.00')).toBeInTheDocument()
    expect(within(march).getByText('-$500.00')).toBeInTheDocument()
    // Net = In + Out, computed client-side.
    expect(within(march).getByText('$300.00')).toBeInTheDocument()
  })

  it('leaves months outside the data blank', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('funds-row')
    expect(within(rows[0]).queryByText(/\$/)).not.toBeInTheDocument()
    expect(within(rows[11]).queryByText(/\$/)).not.toBeInTheDocument()
  })

  it('marks the in-progress month', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('funds-row')
    expect(within(rows[6]).getByText(/in progress/)).toBeInTheDocument()
  })

  it('stripes every other row, blank months included', async () => {
    stubApi({ '/api/budget-year': BUDGET_YEAR })
    render(<BudgetReport />)

    const rows = await screen.findAllByTestId('funds-row')
    expect(rows.map((row) => row.classList.contains('bg-stripe'))).toEqual(
      rows.map((_, index) => index % 2 === 1),
    )
    const table = rows[0].closest('table') as HTMLTableElement
    expect(within(table).getAllByRole('row')[0]).not.toHaveClass('bg-stripe')
  })
})

describe('Year picker', () => {
  it('offers the data-start → current years and refetches on change', async () => {
    const fetchMock = stubApi({
      '/api/budget-year': { ...BUDGET_YEAR, data_start: '2024-03' },
    })
    render(<BudgetReport />)

    const select = await screen.findByLabelText('Year')
    expect(String(fetchMock.mock.calls[0][0])).toBe('/api/budget-year')
    const options = within(select)
      .getAllByRole('option')
      .map((option) => option.textContent)
    expect(options).toEqual(['2025', '2024'])

    fireEvent.change(select, { target: { value: '2024' } })
    expect(
      fetchMock.mock.calls.some((call) =>
        String(call[0]).includes('/api/budget-year?year=2024'),
      ),
    ).toBe(true)
  })
})
