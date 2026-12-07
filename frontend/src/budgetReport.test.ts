import { describe, expect, it } from 'vitest'
import { spendSummary } from './budgetReport.ts'
import { BUDGET_YEAR } from './test/fixtures.ts'

const dataMonths = BUDGET_YEAR.months.filter((row) => row.actual != null)

describe('spendSummary', () => {
  it('totals envelope and fund-paid spending through the last complete month', () => {
    // Mar–Jun: 28,150 from the envelopes plus 3,500 paid from funds,
    // against four months of the 8,000 plan. July is still in progress.
    expect(spendSummary(BUDGET_YEAR)).toEqual({
      spent: 31_650,
      planned: 32_000,
      months: 4,
      through: '2025-06',
    })
  })

  it('never counts the in-progress month', () => {
    const months = BUDGET_YEAR.months.map((row) =>
      row.provisional ? { ...row, actual: 50_000, fund_spent: 50_000 } : row,
    )
    expect(spendSummary({ ...BUDGET_YEAR, months })?.spent).toBe(31_650)
  })

  it('is null before any month has closed', () => {
    const months = BUDGET_YEAR.months.filter(
      (row) => row.actual == null || row.provisional,
    )
    expect(spendSummary({ ...BUDGET_YEAR, months })).toBeNull()
  })

  it('leaves the planned total out when a counted month has no plan', () => {
    // A planned total over fewer months than the spending beside it
    // would not be a comparison.
    const months = dataMonths.map((row) =>
      row.month === '2025-03' ? { ...row, planned: null, variance: null } : row,
    )
    const summary = spendSummary({ ...BUDGET_YEAR, months })
    expect(summary?.spent).toBe(31_650)
    expect(summary?.planned).toBeNull()
  })
})
