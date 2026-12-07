import { useEffect, useState } from 'react'
import type { BudgetYear, BudgetYearMonth } from '../api.ts'
import { fetchBudgetYear } from '../api.ts'
import {
  formatSignedUsd,
  monthLabel,
  spendSummary,
  varianceClass,
  yearOptions,
} from '../budgetReport.ts'
import { formatUsd } from '../ledger.ts'
import { stripeClass } from '../stripe.ts'

const cell = 'px-3.5 py-[11px] text-right'

function MonthCell({ row }: { row: BudgetYearMonth }) {
  return (
    <td className="px-3.5 py-[11px] text-left font-semibold">
      {monthLabel(row.month)}
      {row.provisional && (
        <span className="font-medium text-muted-2"> · in progress</span>
      )}
    </td>
  )
}

function ReportRow({ row, index }: { row: BudgetYearMonth; index: number }) {
  return (
    <tr
      data-testid="report-row"
      className={`border-b border-hairline-2 ${stripeClass(index)}`}
    >
      <MonthCell row={row} />
      <td className={`${cell} text-[#5b6058]`}>
        {row.planned != null && formatUsd(row.planned)}
      </td>
      <td className={cell}>
        {row.mandatory != null && formatUsd(row.mandatory)}
      </td>
      <td className={cell}>
        {row.discretionary != null && formatUsd(row.discretionary)}
      </td>
      <td className={`${cell} font-semibold`}>
        {row.actual != null && formatUsd(row.actual)}
      </td>
      <td className={cell}>
        {row.fund_plan != null && formatUsd(row.fund_plan)}
      </td>
      <td
        className={`${cell}${row.variance != null ? ` ${varianceClass(row.variance)}` : ''}`}
      >
        {row.variance != null && formatSignedUsd(row.variance)}
      </td>
      <td
        className={`${cell} font-bold${
          row.cumulative_variance != null
            ? ` ${varianceClass(row.cumulative_variance)}`
            : ''
        }`}
      >
        {row.cumulative_variance != null &&
          formatSignedUsd(row.cumulative_variance)}
      </td>
    </tr>
  )
}

function FundsRow({ row, index }: { row: BudgetYearMonth; index: number }) {
  // Net = In + Out, derived here — the API carries only the components.
  const net =
    row.funds_in != null && row.funds_out != null
      ? row.funds_in + row.funds_out
      : null
  return (
    <tr
      data-testid="funds-row"
      className={`border-b border-hairline-2 ${stripeClass(index)}`}
    >
      <MonthCell row={row} />
      <td className={cell}>{row.funds_in != null && formatUsd(row.funds_in)}</td>
      <td className={cell}>
        {row.funds_out != null && formatUsd(row.funds_out)}
      </td>
      <td className={`${cell} font-semibold`}>
        {net != null && formatUsd(net)}
      </td>
    </tr>
  )
}

// What left the household, fund-paid purchases included, beside the
// plan for the same months. Plain ink on purpose: this is the size of
// the spending, not a second verdict on it.
function TotalSpent({ report }: { report: BudgetYear }) {
  const summary = spendSummary(report)
  if (summary == null) return null
  return (
    <p
      data-testid="report-total-spent"
      className="num border-t border-hairline px-5.5 py-3.5 text-[12.5px] text-muted"
    >
      Total spent through {monthLabel(summary.through)}:{' '}
      <span className="font-semibold text-ink">{formatUsd(summary.spent)}</span>
      {summary.planned != null && <> · planned {formatUsd(summary.planned)}</>}{' '}
      ({summary.months} {summary.months === 1 ? 'month' : 'months'})
    </p>
  )
}

function BudgetReport() {
  const [report, setReport] = useState<BudgetYear | null>(null)
  // Locked from the first (current-year) response, so picking an older
  // year never shrinks the picker to that year.
  const [years, setYears] = useState<number[]>([])

  useEffect(() => {
    void fetchBudgetYear().then((initial) => {
      setReport(initial)
      setYears(yearOptions(initial))
    })
  }, [])

  const changeYear = async (year: number) => {
    setReport(await fetchBudgetYear(year))
  }

  return (
    <div data-testid="view-budget-report" className="flex flex-col gap-5">
      <section className="overflow-hidden rounded-card border border-card-border bg-card">
        <div className="flex items-center justify-between gap-3 border-b border-hairline px-5.5 py-4.5">
          <h2 className="text-sm font-bold">Plan vs. actual</h2>
          <label className="flex items-center gap-2 text-[11px] font-semibold text-muted-2 uppercase">
            Year
            <select
              value={report?.year ?? ''}
              onChange={(event) => void changeYear(Number(event.target.value))}
              className="rounded-input border border-input-border bg-card px-2.5 py-1.5 text-[13px] font-semibold normal-case"
            >
              {years.map((year) => (
                <option key={year} value={year}>
                  {year}
                </option>
              ))}
            </select>
          </label>
        </div>
        <div className="overflow-x-auto">
          <table className="num w-full border-collapse text-[12.5px] whitespace-nowrap">
            <thead>
              <tr className="bg-[#faf8f3] text-muted-2">
                <th className="px-3.5 py-2.5 text-left font-semibold">Month</th>
                <th className="px-3.5 py-2.5 text-right font-semibold">
                  Planned
                </th>
                <th className="px-3.5 py-2.5 text-right font-semibold">
                  Mandatory
                </th>
                <th className="px-3.5 py-2.5 text-right font-semibold">
                  Discretionary
                </th>
                <th className="px-3.5 py-2.5 text-right font-semibold">
                  Actual
                </th>
                <th className="px-3.5 py-2.5 text-right font-semibold">
                  Fund plan
                </th>
                <th className="px-3.5 py-2.5 text-right font-semibold">
                  Variance
                </th>
                <th className="px-3.5 py-2.5 text-right font-bold text-ink">
                  Cumulative
                </th>
              </tr>
            </thead>
            <tbody>
              {report?.months.map((row, index) => (
                <ReportRow key={row.month} row={row} index={index} />
              ))}
            </tbody>
          </table>
        </div>
        {report != null && <TotalSpent report={report} />}
      </section>
      {/* Saving and fund-paid spending, visible and netted — apart from
          the discipline numbers above, where a delivery-month draw would
          read as a blown month. */}
      <section className="overflow-hidden rounded-card border border-card-border bg-card">
        <div className="border-b border-hairline px-5.5 py-4.5">
          <h2 className="text-sm font-bold">Funds flow</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="num w-full border-collapse text-[12.5px] whitespace-nowrap">
            <thead>
              <tr className="bg-[#faf8f3] text-muted-2">
                <th className="px-3.5 py-2.5 text-left font-semibold">Month</th>
                <th className="px-3.5 py-2.5 text-right font-semibold">In</th>
                <th className="px-3.5 py-2.5 text-right font-semibold">Out</th>
                <th className="px-3.5 py-2.5 text-right font-bold text-ink">
                  Net
                </th>
              </tr>
            </thead>
            <tbody>
              {report?.months.map((row, index) => (
                <FundsRow key={row.month} row={row} index={index} />
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

export default BudgetReport
