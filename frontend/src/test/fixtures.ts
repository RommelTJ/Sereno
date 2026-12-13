// Shared API fixtures. Accounts mirror the seed dimension rows: table
// columns map by kind, except the three brokerage funds, which map by name.

import type { BudgetMonth, Forecast, Sourcing } from '../api.ts'

const account = (
  id: number,
  name: string,
  kind: string,
  emoji: string | null = null,
  overrides: Partial<{
    tax_treatment: string
    is_liability: boolean
    is_investable: boolean
    withdrawal_priority: number | null
    access_age: number | null
    owner: string | null
    active: boolean
  }> = {},
) => ({
  id,
  name,
  kind,
  emoji,
  tax_treatment: 'NONE',
  owner: null,
  is_liability: false,
  is_investable: false,
  withdrawal_priority: null,
  access_age: null,
  active: true,
  ...overrides,
})

const investable = (priority: number, tax_treatment = 'LTCG') => ({
  is_investable: true,
  withdrawal_priority: priority,
  tax_treatment,
})

export const ACCOUNTS = [
  account(1, 'Ethereum', 'eth', '⚡', investable(1)),
  account(2, 'VFIAX', 'brokerage_fund', '📈', investable(2)),
  account(3, 'VTIAX', 'brokerage_fund', '🌍', investable(2)),
  account(4, 'VGSH', 'brokerage_fund', '🏦', investable(2)),
  account(5, 'Retirement', '401k', '🏖️', {
    ...investable(3, 'ORDINARY'),
    access_age: 59.5,
    owner: 'you',
  }),
  account(6, 'Home', 'home', '🏠'),
  account(7, 'Chase checking', 'cash', '💵'),
  account(8, 'Vanguard Cash Plus', 'cash_plus', '💵'),
  account(9, 'Car', 'car', '🚗'),
  account(10, 'Mortgage', 'mortgage', '🏡', { is_liability: true }),
]

// The fresh-install scenario (issue #47): every account was created from
// Settings, so all of them sit at the POST /api/accounts defaults —
// invisible to every planner until classified.
export const UNCLASSIFIED_ACCOUNTS = ACCOUNTS.map((account) => ({
  ...account,
  kind: 'other',
  tax_treatment: 'NONE',
  is_investable: false,
  withdrawal_priority: null,
  access_age: null,
}))

// Exactly as GET /api/net-worth returns it: last-12-months series (oldest
// first), current = newest month, investable = that month's total across
// the investable accounts, yoy vs. the same month a year earlier.
export const NET_WORTH = {
  current: 1_744_000,
  investable: 1_500_000,
  yoy: 0.057,
  series: [
    { month: '2025-07', net_worth: 1_480_000 },
    { month: '2025-08', net_worth: 1_505_000 },
    { month: '2025-09', net_worth: 1_530_000 },
    { month: '2025-10', net_worth: 1_552_000 },
    { month: '2025-11', net_worth: 1_575_000 },
    { month: '2025-12', net_worth: 1_600_000 },
    { month: '2026-01', net_worth: 1_622_000 },
    { month: '2026-02', net_worth: 1_648_000 },
    { month: '2026-03', net_worth: 1_672_000 },
    { month: '2026-04', net_worth: 1_695_000 },
    { month: '2026-05', net_worth: 1_717_300 },
    { month: '2026-06', net_worth: 1_744_000 },
  ],
}

// Exactly as GET /api/budget-month returns June 2026: baseline = the month's
// stored funding, safe_to_spend = baseline − total_spent. Entertainment is
// over budget; Travel has no plan yet (planned 0). rollover_assigned is the
// sum of the month's rollover fund entries — $600 of May's leftover already
// given a job. envelopes_reserved is the room left in Groceries ($113) and
// Gas ($36) — over-budget Entertainment reserves nothing — and
// free_after_envelopes is safe_to_spend minus it.
export const BUDGET_MONTH: BudgetMonth = {
  month: '2026-06',
  baseline: 5_200,
  rollover_assigned: 600,
  total_spent: 1_530,
  safe_to_spend: 3_670,
  envelopes_reserved: 149,
  free_after_envelopes: 3_521,
  categories: [
    {
      id: 1,
      name: 'Groceries',
      emoji: '🛒',
      planned: 500,
      spent: 387,
      remaining: 113,
      modified_seq: null,
    },
    {
      id: 2,
      name: 'Gas',
      emoji: '🛢️',
      planned: 100,
      spent: 64,
      remaining: 36,
      modified_seq: null,
    },
    {
      id: 3,
      name: 'Entertainment',
      emoji: '🤪',
      planned: 500,
      spent: 546,
      remaining: -46,
      modified_seq: null,
    },
    {
      id: 4,
      name: 'Travel',
      emoji: '✈️',
      planned: 0,
      spent: 0,
      remaining: 0,
      modified_seq: null,
    },
  ],
  activity: [
    {
      type: 'expense',
      id: 5,
      txn_date: '2026-06-26',
      amount: 28.4,
      category: 'Entertainment',
      source: null,
      source_label: null,
      note: 'Poke — treat yourself',
      category_id: 3,
      funded_from: 'discretionary',
      fund_id: null,
      account_id: null,
      is_fixed: false,
      budget_month: '2026-06',
      tax_treatment: null,
      pending: false,
    },
    {
      type: 'expense',
      id: 3,
      txn_date: '2026-06-10',
      amount: 387,
      category: 'Groceries',
      source: null,
      source_label: null,
      note: null,
      category_id: 1,
      funded_from: 'discretionary',
      fund_id: null,
      account_id: null,
      is_fixed: false,
      budget_month: '2026-06',
      tax_treatment: null,
      pending: false,
    },
    // A fund entry: the fund's name rides in the category slot, the entry
    // source passes through, and the table has no title or note column —
    // nor an edit affordance, so its edit-form fields are all null.
    {
      type: 'fund',
      id: 9,
      txn_date: '2026-06-01',
      amount: 500,
      category: 'Emergency fund',
      source: 'monthly_plan',
      source_label: null,
      note: null,
      category_id: null,
      funded_from: null,
      fund_id: null,
      account_id: null,
      is_fixed: null,
      budget_month: null,
      tax_treatment: null,
      pending: null,
    },
    // An income row's title lives in source_label (migration 0008 moved
    // the old title-style notes there), leaving note as a true note.
    {
      type: 'income',
      id: 2,
      txn_date: '2026-05-27',
      amount: 2_400,
      category: null,
      source: 'paycheck',
      source_label: 'Spouse paycheck',
      note: null,
      category_id: null,
      funded_from: null,
      fund_id: null,
      account_id: null,
      is_fixed: null,
      budget_month: '2026-06',
      tax_treatment: null,
      pending: false,
    },
  ],
}

// The month before BUDGET_MONTH, as the Safe-to-spend leftover line reads
// it: May closed with $1,000 of safe-to-spend left over. Only month and
// safe_to_spend matter to the line; the rest rides along for the type.
export const MAY_BUDGET_MONTH: BudgetMonth = {
  ...BUDGET_MONTH,
  month: '2026-05',
  safe_to_spend: 1_000,
  rollover_assigned: 0,
}

const blankReportMonth = (month: string) => ({
  month,
  planned: null,
  mandatory: null,
  discretionary: null,
  actual: null,
  fund_plan: null,
  fund_spent: null,
  variance: null,
  cumulative_variance: null,
  funds_in: null,
  funds_out: null,
  provisional: false,
})

// Every data month saves the same $500 through its fund plans — part of
// the $8,000 monthly plan, and counted in the variance beside the
// envelope spending.
const FUND_PLAN = 500

const reportMonth = (
  month: string,
  planned: number,
  mandatory: number,
  discretionary: number,
  cumulative: number,
  fundsIn: number,
  fundsOut = 0,
  provisional = false,
) => ({
  month,
  planned,
  mandatory,
  discretionary,
  actual: mandatory + discretionary,
  fund_plan: FUND_PLAN,
  // Every draw in this fixture paid for an expense, so what left the
  // funds is what was spent from them.
  fund_spent: Math.abs(fundsOut),
  variance: planned - (mandatory + discretionary) - FUND_PLAN,
  cumulative_variance: cumulative,
  funds_in: fundsIn,
  funds_out: fundsOut,
  provisional,
})

// The yearly report exactly as GET /api/budget-year returns it: a mid-year
// picture where the data starts in March and July is still in progress, so
// both edges of the coverage window render blank.
export const BUDGET_YEAR = {
  year: 2025,
  data_start: '2025-03',
  months: [
    blankReportMonth('2025-01'),
    blankReportMonth('2025-02'),
    reportMonth('2025-03', 8000, 4200, 2800, 500, 800, -500),
    reportMonth('2025-04', 8000, 4300, 3900, -200, 500),
    reportMonth('2025-05', 8000, 3600, 2500, 1200, 500),
    reportMonth('2025-06', 8000, 4000, 2850, 1850, 1000, -3000),
    reportMonth('2025-07', 8000, 1500, 900, 6950, 500, 0, true),
    blankReportMonth('2025-08'),
    blankReportMonth('2025-09'),
    blankReportMonth('2025-10'),
    blankReportMonth('2025-11'),
    blankReportMonth('2025-12'),
  ],
}

// The category dimension exactly as GET /api/categories returns it: each
// active envelope with its planned amount resolved for the month.
export const CATEGORIES = [
  { id: 1, name: 'Groceries', emoji: '🛒', is_mandatory: true, planned: 500 },
  { id: 2, name: 'Gas', emoji: '🛢️', is_mandatory: false, planned: 100 },
  { id: 3, name: 'Entertainment', emoji: '🤪', is_mandatory: false, planned: 500 },
  { id: 4, name: 'Travel', emoji: '✈️', is_mandatory: false, planned: 0 },
]

// Quick links exactly as GET /api/quick-links returns them, in the user's
// order. Fake URLs only — the real institution links live in the local
// database, never in the public repo.
export const QUICK_LINKS = [
  { id: 1, label: 'Chase', url: 'https://bank.example.com/accounts' },
  { id: 2, label: 'Vanguard', url: 'https://broker.example.com/login' },
]

// Active funds, exactly as GET /api/funds returns them: dimension rows plus
// the latest fund_entry balance and the server-derived note. The Bike fund
// is fully funded and the only one with hand-typed details; the Travel
// fund is open-ended (no target) and has no emoji, covering the
// plain-name fallback.
export const FUNDS = [
  {
    id: 1,
    name: 'Emergency fund',
    emoji: '🚨',
    kind: 'sinking',
    target_amount: 30_000,
    target_date: null,
    monthly_plan: 500,
    balance: 10_000,
    note: '$500 / mo · ~3.3 yrs to target',
    details: null,
  },
  {
    id: 2,
    name: 'Bike fund',
    emoji: '🚲',
    kind: 'goal',
    target_amount: 10_000,
    target_date: '2026-07-01',
    monthly_plan: null,
    balance: 10_000,
    note: '✓ fully funded — ready to spend',
    details: 'Frame — $6,400\nWheels — $2,100',
  },
  {
    id: 3,
    name: 'Travel fund',
    emoji: null,
    kind: 'sinking',
    target_amount: null,
    target_date: null,
    monthly_plan: 300,
    balance: 4_200,
    note: '$300 / mo · open-ended',
    details: null,
  },
]

export const balance = (
  account_id: number,
  as_of_date: string,
  balance_usd: number,
  quantity: number | null = null,
  unit_price: number | null = null,
) => ({ account_id, as_of_date, balance_usd, quantity, unit_price })

// Two months, newest first, exactly as GET /api/ledger returns them.
// Liability balances (Mortgage) are positive, as stored.
// June net worth = 70k+700k+250k+130k+350k+350k+9k+20k+15k − 150k = 1,744,000.
export const LEDGER = [
  {
    month: '2026-06',
    net_worth: 1_744_000,
    balances: [
      balance(1, '2026-06-01', 70_000, 20, 3_500),
      balance(2, '2026-06-01', 700_000),
      balance(3, '2026-06-01', 250_000),
      balance(4, '2026-06-01', 130_000),
      balance(5, '2026-06-01', 350_000),
      balance(6, '2026-06-01', 350_000),
      balance(7, '2026-06-01', 9_000),
      balance(8, '2026-06-01', 20_000),
      balance(9, '2026-06-01', 15_000),
      balance(10, '2026-06-01', 150_000),
    ],
  },
  {
    month: '2026-05',
    net_worth: 1_717_300,
    balances: [
      balance(1, '2026-05-01', 68_000, 20, 3_400),
      balance(2, '2026-05-01', 690_000),
      balance(3, '2026-05-01', 246_000),
      balance(4, '2026-05-01', 128_000),
      balance(5, '2026-05-01', 345_000),
      balance(6, '2026-05-01', 349_000),
      balance(7, '2026-05-01', 7_000),
      balance(8, '2026-05-01', 20_000),
      balance(9, '2026-05-01', 15_000),
      balance(10, '2026-05-01', 150_700),
    ],
  },
]

// GET /api/ledger serves one page of months plus the has_more signal.
// A stub that is not exercising paging sends the whole fixture as a
// single final page.
export const ledgerPage = (
  months: (typeof LEDGER)[number][],
  has_more = false,
) => ({ months, has_more })

export const LEDGER_PAGE = ledgerPage(LEDGER)

// Planning config, exactly as the config GETs resolve it: the effective
// row (latest effective_date on or before today). Values mirror the seed —
// sanitized handoff placeholders, never real finances.
export const ASSUMPTION = {
  id: 1,
  effective_date: '2026-01-01',
  return_pct: 7,
  inflation_pct: 3,
  eth_growth_pct: null,
  staking_yield_pct: null,
}

export const SPEND_PLAN = {
  id: 1,
  effective_date: '2026-01-01',
  annual_target: 45_000,
  initial_rate: 0.0294,
  guardrail_band: 0.2,
  drawdown_start: null,
  anchor_mode: 'stamp_at_drawdown',
  floor_annual: null,
  bridge_raise_coverage: 1.5,
  bridge_cut_coverage: 1,
}

// GET /api/spend-bands as the seed configures it: a step up through
// the peak travel years, then an open-ended step down — placeholder
// figures around the 45,000 plan.
export const SPEND_BANDS = [
  {
    id: 1,
    start_year: 2030,
    end_year: 2044,
    annual_amount: 55_000,
    note: 'peak travel years',
  },
  {
    id: 2,
    start_year: 2045,
    end_year: null,
    annual_amount: 38_000,
    note: 'slower years, mortgage gone',
  },
]

// GET /api/mortgage as the seed configures it: $150,000.00 at 3%, $1,075.00
// P&I plus $200.00 extra against a June 2026 balance, which amortizes in
// 140 months — February 2038 — against 172 on P&I alone.
export const MORTGAGE = {
  id: 1,
  effective_date: '2026-01-01',
  account_id: 10,
  annual_rate: 0.03,
  monthly_pi: 1075,
  monthly_extra: 200,
  monthly_escrow: 450,
  derived: {
    balance: 150_000,
    balance_as_of: '2026-06-30',
    payoff_date: '2038-02-01',
    payoff_age: 50,
    remaining_months: 140,
    remaining_interest: 27_858.77,
    months_saved: 32,
    interest_saved: 6840.04,
    payment_real_at_payoff: 903.11,
  },
}

// GET /api/guardrails evaluated at the plan's annual target — the
// bootstrap state, with under a year of spending history and no
// drawdown scheduled: June's 1.5M investable at $45,000/yr is a 3.00%
// rate, inside the ±20% band around the 2.94% anchor.
export const GUARDRAILS = {
  investable: 1_500_000,
  spend: 45_000,
  annual_target: 45_000,
  spend_source: 'target',
  spend_months: 2,
  drawdown_start: null,
  rate: 0.03,
  initial_rate: 0.0294,
  anchor_mode: 'stamp_at_drawdown',
  entered_rate: 0.0294,
  stamped_rate: null,
  band: 0.2,
  lower: 0.02352,
  upper: 0.03528,
  zone: 'hold',
  raise_trigger: 1_913_265.31,
  cut_trigger: 1_275_510.2,
  four_percent_spend: 60_000,
  bridge: null,
  binding: null,
}

// The bridge block of GET /api/guardrails once an account is gated:
// 850,000 reachable against 9.25 years of a 70,000 plan before a 59.5
// gate opens in 2036, with a 30,000 floor from the mandatory envelopes.
// Placeholder values, like everything else here.
export const BRIDGE = {
  accessible: 850_000,
  first_unlock_age: 59.5,
  unlock_year: 2036,
  years_to_unlock: 9.25,
  need: 647_500,
  coverage: 1.31274,
  floor: 30_000,
  floor_source: 'mandatory',
  floor_need: 277_500,
  floor_coverage: 3.06306,
  raise_coverage: 1.5,
  cut_coverage: 1,
  zone: 'hold',
  raise_trigger: 971_250,
  cut_trigger: 647_500,
  floor_trigger: 277_500,
  trigger_year: 2026,
}

// GET /api/social-security resolves the latest row per person, 'you' first.
export const SOCIAL_SECURITY = [
  {
    id: 1,
    person: 'you',
    effective_date: '2026-01-01',
    start_age: 67,
    monthly_amount: 1_500,
  },
  {
    id: 2,
    person: 'spouse',
    effective_date: '2026-01-01',
    start_age: 67,
    monthly_amount: 1_400,
  },
]

// GET /api/tax-params returns every year ascending, brackets parsed.
export const TAX_PARAMS = [
  {
    tax_year: 2026,
    filing_status: 'MFJ',
    ltcg_0_ceiling: 98_900,
    ltcg_15_ceiling: 600_050,
    niit_rate: 0.038,
    niit_threshold: 250_000,
    state_treatment: 'CA_ordinary',
    std_deduction: 30_000,
    ordinary_brackets: [
      { rate: 0.1, upto: 24_800 },
      { rate: 0.12, upto: 100_800 },
      { rate: 0.22, upto: 211_400 },
      { rate: 0.24, upto: null },
    ],
    state_brackets: [
      { rate: 0.01, upto: 21_512 },
      { rate: 0.02, upto: 50_998 },
      { rate: 0.093, upto: null },
    ],
    state_std_deduction: 11_080,
    state_exemption_credit: 298,
  },
]

// GET /api/forecast with the seeded config: a flat 1.6M across the
// buckets at $45,000/yr that never runs out, Social Security joining
// at 67. Flat balances keep chart heights easy to reason about. With
// no purchases planned, the baseline mirrors the headline outcome.
const FORECAST_SERIES = Array.from({ length: 100 - 38 + 1 }, (_, i) => ({
  age: 38 + i,
  eth: 200_000,
  brokerage: 800_000,
  retirement: 600_000,
  hsa: 0,
  ss_income: 38 + i >= 67 ? 34_800 : 0,
}))

export const FORECAST: Forecast = {
  spend: 45_000,
  annual_target: 45_000,
  start_age: 38,
  bands: [],
  return_pct: 7,
  inflation_pct: 3,
  eth_growth_pct: null,
  ss_you: 1_500,
  ss_spouse: 1_400,
  ss_start: 67,
  tax_year: 2026,
  first_unlock_age: 59.5,
  purchases: [],
  series: FORECAST_SERIES,
  run_out_age: null,
  balance_at_100: 5_512_345,
  unaffordable: [],
  baseline: {
    run_out_age: null,
    balance_at_100: 5_512_345,
    series: FORECAST_SERIES,
  },
  purchase_costs: [],
  sensitivity: [
    { spend: 30_000, run_out_age: null, balance_at_100: 7_200_000 },
    { spend: 45_000, run_out_age: null, balance_at_100: 5_512_345 },
    { spend: 60_000, run_out_age: null, balance_at_100: 3_100_000 },
    { spend: 75_000, run_out_age: 92, balance_at_100: 350_000 },
    { spend: 90_000, run_out_age: 71, balance_at_100: 0 },
  ],
  warnings: [],
}

// GET /api/sourcing at age 38: staking is the only income, the whole
// gap fits ETH's 0% headroom, and the 401(k) reports its gate.
export const SOURCING: Sourcing = {
  target_net: 45_000,
  annual_target: 45_000,
  age: 38,
  tax_year: 2026,
  ss_income: 0,
  staking_income: 3_000,
  income: 3_000,
  ordinary_tax: 0,
  federal_ordinary_tax: 0,
  state_ordinary_tax: 0,
  gap: 42_000,
  headroom: 98_900,
  steps: [
    {
      name: 'ETH',
      treatment: 'LTCG',
      gross: 42_000,
      tax: 0,
      federal_tax: 0,
      state_tax: 0,
      net: 42_000,
      note: null,
      access_age: null,
    },
    {
      name: 'Brokerage',
      treatment: 'LTCG',
      gross: 0,
      tax: 0,
      federal_tax: 0,
      state_tax: 0,
      net: 0,
      note: null,
      access_age: null,
    },
    {
      name: '401(k)',
      treatment: 'ORDINARY',
      gross: 0,
      tax: 0,
      federal_tax: 0,
      state_tax: 0,
      net: 0,
      note: 'locked until age 59.5',
      access_age: 59.5,
    },
  ],
  net_delivered: 45_000,
  shortfall: 0,
  warnings: [],
}
