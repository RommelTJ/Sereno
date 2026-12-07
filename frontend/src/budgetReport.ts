// View-model helpers for the Budget report view and its Dashboard card.

import type { BudgetYear } from './api.ts'
import { formatUsd } from './ledger.ts'

// "2025-03" → "Mar" — the year lives in the picker, so rows stay terse.
export function monthLabel(month: string): string {
  const [year, monthNumber] = month.split('-').map(Number)
  return new Date(year, monthNumber - 1).toLocaleDateString('en-US', {
    month: 'short',
  })
}

// Variances carry their sign: "+$500" is under plan, "-$700" over.
export const formatSignedUsd = (value: number): string =>
  value < 0 ? formatUsd(value) : `+${formatUsd(value)}`

export const varianceClass = (value: number): string =>
  value < 0 ? 'text-red-text' : 'text-accent'

// The picker spans the data: the data-start year through the initially
// served (current) year, newest first — no data yet means just that year.
export function yearOptions(report: BudgetYear): number[] {
  const first = report.data_start
    ? Number(report.data_start.slice(0, 4))
    : report.year
  const years: number[] = []
  for (let year = report.year; year >= first; year--) {
    years.push(year)
  }
  return years
}

export interface SpendSummary {
  spent: number
  planned: number | null
  months: number
  through: string
}

// Total spending through the last complete month: envelope spending
// plus what the funds paid for, the money that actually left the
// household. Informational, beside the planned total for the same
// months — which is left out when any counted month has no plan, since
// a plan over fewer months would not be a comparison. The in-progress
// month never counts: it undercounts until it closes.
export function spendSummary(report: BudgetYear): SpendSummary | null {
  const complete = report.months.filter(
    (row) => !row.provisional && row.actual != null,
  )
  const last = complete.at(-1)
  if (last == null) return null
  const everyMonthPlanned = complete.every((row) => row.planned != null)
  return {
    spent: complete.reduce(
      (sum, row) => sum + (row.actual ?? 0) + (row.fund_spent ?? 0),
      0,
    ),
    planned: everyMonthPlanned
      ? complete.reduce((sum, row) => sum + (row.planned ?? 0), 0)
      : null,
    months: complete.length,
    through: last.month,
  }
}
