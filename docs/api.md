# API endpoints

Interactive docs at <http://localhost:8000/docs>.

The balances slice:

- `GET /api/accounts` — the account dimension rows (name, emoji, kind,
  tax treatment, owner, liability and investable flags, withdrawal
  priority, and access age; inactive accounts stay listed with
  `active: false` so
  history keeps its labels), ordered by `sort_order` then id, so every
  consumer — the ledger columns, the balance form picker, the Settings
  cards — renders the user-defined order.
- `POST /api/accounts` — creates an asset or liability: inserts the
  `account` row (name, emoji, `is_liability`; kind `other`, net-worth-only
  until classified) plus an initial `balance_entry` dated today. The
  initial value is set here only — later values go through the ledger. A
  blank name or negative initial value is a 422; a name matching an active
  account (case-insensitive) is a 409. Liabilities are stored positive and
  displayed negative.
- `PUT /api/accounts/{id}` — classifies an account for the planners:
  kind, tax treatment, the investable flag, withdrawal priority (1 ETH,
  2 brokerage, 3 401(k), 4 HSA), access age, and owner (`you`, `spouse`,
  or `joint`), revised in place — the account row is a dimension, like an
  envelope rename, so history is unaffected. This is what lets an account
  created through the UI feed Guardrails (investable), Sourcing, and
  Forecast (priority buckets). Owner is what decides *whose* age a gate is
  read against, so it matters wherever `access_age` is set. A liability
  can never be investable or hold a priority; unknown kinds, treatments or
  owners, out-of-range priorities, and negative access ages are 422s.
- `PUT /api/accounts/order` — persists a user-defined display order:
  the body's `ids` must be exactly the active account ids (a 422
  otherwise), and each id's position becomes its `sort_order`. Accounts
  created afterwards append at the end (`MAX(sort_order) + 1` — SQLite
  sorts NULLs first, so an unset order would jump to the top), and
  inactive accounts keep their stale order, since they never render in
  an ordered surface.
- `POST /api/accounts/{id}/deactivate` — soft remove: the account drops out
  of the pickers and stops carrying forward, but the months it was really
  entered keep counting in net worth and its name frees up for reuse. No
  hard delete — history is append-only.
- `POST /api/balance-entries` — appends a dated balance row for an account.
  Send `balance_usd` for USD accounts, or `quantity` + `unit_price` for
  ETH-style holdings (USD is derived as quantity × price). Rows are never
  updated — history is kept. `cost_basis` is optional and in **dollars**,
  not cents: the account's aggregate basis, which the withdrawal
  waterfall prices gains against. It is an annual figure — record it
  once the year's tax documents are final — so omitting it means
  unchanged rather than zero, and the last one recorded still stands.
  A negative basis is a 422.
- `GET /api/ledger` — one page of months, newest first: `months`, one group
  per month with the canonical per-account balances and that month's net
  worth, plus `has_more`. A month's balance for an account is the latest
  entry **on or before** the month's end (carry-forward), so an account
  entered in January still counts in March; within a month the latest entry
  wins. `limit` (default 12, max 120) sizes the page and `before=YYYY-MM`
  asks for the months older than that one, so a caller walks back through
  history by handing back the page's oldest month; `has_more` says when to
  stop. A page is whole months — one month is one row per account, so a row
  limit would cut a month in half — which is also what bounds the work: the
  monthly view joins every month against every entry, so an unbounded read
  grows quadratically with history.
- `GET /api/net-worth` — current net worth, year-over-year change vs. the same
  month a year earlier (`null` until 12 months of history exist), and the
  last-12-months series for the sparkline. `investable` is the same latest
  month's total across every `is_investable` account — the money that can
  actually be spent, without the house — and the figure
  `GET /api/guardrails` divides by, so the header and the guardrails agree;
  `null`, like `current`, when there are no balances.

The quick links slice (the Ledger's bookmarks):

- `GET /api/quick-links` — the user-managed institution URLs shown
  beside the Ledger's balance form, ordered by `sort_order` then id.
- `POST /api/quick-links` — creates a link. Label and URL are stripped
  and must be non-blank (a 422 otherwise); a URL without a scheme gets
  `https://` prefixed — host, path, and query stored verbatim — so it
  opens absolutely instead of resolving relative to the app. New links
  append at the end of the order.
- `PUT /api/quick-links/order` — persists a user-defined display
  order, the mirror of the account and category reorder endpoints:
  the body's `ids` must be exactly the quick link ids (a 422
  otherwise), and each id's position becomes its `sort_order`.
- `PUT /api/quick-links/{id}` — revises a link's label and URL in
  place, under the same validation as creation.
- `DELETE /api/quick-links/{id}` — removes the link outright, the
  API's one hard delete: quick links are navigation utilities with no
  facts attached, so there is no history for a soft flag to protect.

The budget slice:

- `GET /api/categories` — the category dimension with each envelope's planned
  amount for a month (`?month=YYYY-MM`, default the current month). Plans are
  effective-dated: the latest `category_plan` row on or before the month wins.
  Each row carries `is_mandatory` — spend that can't be cut (Groceries,
  Mortgage…) vs discretionary, the axis the budget report splits real
  spending on. Ordered by `sort_order` then id, like accounts, and the
  budget month's envelope list follows the same order.
- `POST /api/categories` — creates an envelope: inserts the `category` row
  (name, emoji, and an optional `is_mandatory`, default false) plus its
  initial `category_plan` row (`effective_month` defaults to the current
  month). A blank name or negative planned amount is a 422; a name matching
  an active category (case-insensitive) is a 409.
- `POST /api/categories/{id}/plan` — appends a new effective-dated plan row
  (the append-only config pattern — revisions never update in place; the
  latest row per month wins). New and revised envelopes flow into the
  Safe-to-spend select, envelope bars, and budget-month math with no
  further wiring.
- `PUT /api/categories/order` — persists a user-defined envelope order,
  the exact mirror of `PUT /api/accounts/order`: `ids` must be exactly
  the active category ids, positions become `sort_order`, and new
  envelopes append at the end.
- `PUT /api/categories/{id}` — revises an envelope's name, emoji, and
  mandatory flag in place, a full replace (a null emoji clears it; an
  omitted `is_mandatory` reads false, so the form always says where the
  category stands). The category row is a dimension, not a fact, so its
  identity is mutable; plans and expense lines keep their history. A
  blank name is a 422; a name matching another active category
  (case-insensitive) is a 409 — the check excludes the category itself,
  so case-only renames work.
- `POST /api/categories/{id}/archive` — soft remove, like account
  deactivation: flips `category.active` to 0 so the envelope drops out
  of listings and the budget-month envelope list, while its plans and
  expense lines keep counting in history and its name frees up for
  reuse. No hard delete.
- `POST /api/expenses` — appends a spending line. `budget_month` defaults to
  the transaction's month; pass a later month to prepay. An optional `note`
  ("Anniversary dinner") titles the row in the activity feeds, with the
  category moving to the subtitle. An optional `pending` flag (default
  false) marks a provisional amount — Lyft consolidates a day's rides
  into one charge, bars add tips after settlement — rendered as a ⚠️
  beside the row's title until the settled amount is trued up; pending
  lines still count in every total, since the money has already left
  and the known amount is a floor. `funded_from` is
  `discretionary` or `fund` (then `fund_id` is required, and `category_id`
  is normally omitted — the fund itself says what the spend was for, and
  the envelope math never counts fund-funded lines). A discretionary
  line marks its envelope modified for its budget month — the
  `modified_seq` that `GET /api/budget-month` reports — in the same
  transaction; fund-funded and uncategorized lines mark nothing. Fund spending
  draws the fund down in the same transaction: a `fund_entry` with
  `source = 'spend'`, the balance minus the amount, and a negative
  contribution is appended, dated the transaction — and an expense that
  exceeds the fund's balance is a 422, since a fund is an earmark over
  real cash. A backdated draw — a receipt logged after the fund's next
  entry, such as the 1st's monthly contribution — takes the balance as
  of its own date, and every later entry shifts down by the amount in
  the same transaction, so the draw lowers the current balance and each
  entry keeps its own delta in the fund log (issue #172). The overdraw
  guard checks the lowest balance from the draw's date onward: money a
  later top-up adds can't cover an earlier draw.
- `POST /api/income` — appends an income/funding event (paycheck, transfer,
  staking, …). `budget_month` is the month the inflow funds — the seed's
  Jun 27 paycheck funds July. An optional `source_label` ("Spouse paycheck")
  is the row's display title — the context the `source` enum can't carry —
  and `note` is a true note beside it; migration 0008 moved the old
  title-style notes into `source_label`, so existing rows kept their titles.
  `pending` marks a provisional inflow the same way — flagged with ⚠️ in
  the feed while still counting toward the month's funding. An optional
  `drawn_from_fund_id` names the sinking fund the inflow came out of,
  making month funding from a fund one action instead of an income row
  plus a hand-entered balance correction: the paired `'spend'` fund entry
  appends in the same transaction — fund spending in reverse, dated the
  transaction, balance minus the amount, backdating the same way — a
  draw exceeding the fund's balance is a 422 (`income draw exceeds fund balance`) that writes
  nothing, and an unknown fund a 404. Because `'spend'` entries stay out
  of the headline, the feed, and the budget-year transfers line, the
  income row remains the only mover of safe-to-spend: the gross inflow
  shows once and the fund quietly steps down.
- `PUT /api/expenses/{id}` / `DELETE /api/expenses/{id}` — corrects or
  removes a spending line: pending charges settle (Lyft consolidates a
  day's rides into one charge, bars add tips) and typos happen, and
  nothing references an expense row, so the edit revises in place and the
  delete is a hard delete. The edit is a full replace under the create
  body's validation, `budget_month` and `pending` included — an edit
  that omits `pending` clears the flag, which is how a settled charge
  drops its ⚠️ — so an item can be
  reassigned to the right month (the prepay pattern). A fund-funded row
  never touches its paired `'spend'` entry — each fund entry snapshots a
  balance, so removing a mid-chain row would not restore it; instead a
  compensating `'spend'`-source entry is appended, dated today — the day
  the correction happened — and shifting any later-dated entry, such as
  a future-dated top-up, the way a backdated draw does: a full reversal on delete or a funding-source change, a single
  delta on a same-fund amount edit, with the overdraw guard re-applied
  either way — a 422 writes nothing. `'spend'` entries stay out of the
  headline, the feed, and the budget-year transfers line, so a
  correction never moves safe-to-spend and nothing double-counts.
  Both mark the envelope modified, on the same rule as the create —
  only discretionary lines count. Any saved edit counts, a note-only
  one included, and so does a delete that leaves the envelope with no
  spend: the row is gone, so the mark in `category_modification` is the
  only trace. An edit that moves a line — to another envelope, another
  budget month, or onto a fund — marks the envelope it left as well,
  first, so the destination ranks above it; a line switched from a fund
  to discretionary marks the envelope it joins.
- `PUT /api/income/{id}` / `DELETE /api/income/{id}` — the same for income
  events: a full replace (an omitted title or note really clears),
  `budget_month` defaulting from the txn date, and a hard delete — the
  month's funding baseline follows immediately. A drawn row is corrected
  exactly like a fund-funded expense, with compensating `'spend'` entries
  dated today: a single delta on a same-fund amount edit, a full reversal
  on delete or when the draw is cleared — the full replace means an
  omitted `drawn_from_fund_id` really clears it — a reverse-and-redraw on
  a fund change, and the overdraw guard re-applied before anything is
  written, so a 422 changes nothing.
- `GET /api/budget-month` — the computed month (`?month=`, default current):
  per-category planned/spent/remaining envelopes (overspend is allowed and
  goes negative), the Safe-to-spend headline
  (`baseline − fund_contributions − total_spent`, where the baseline is the
  month's stored funding — never recomputed from live spend), and the
  activity list — expense lines, income events, and fund entries merged
  newest first. Two derived fields answer "can a one-off purchase happen
  this month?", which early in the month the headline cannot — it still
  holds money the envelopes are going to claim. `envelopes_reserved` is
  what the envelopes with room left are still expected to take: the sum
  of each envelope's `planned − spent`, floored at zero.
  `free_after_envelopes` is `safe_to_spend − envelopes_reserved`,
  equivalently `baseline − fund_contributions` minus each envelope at
  the larger of its plan or its spend. An overspent envelope reserves
  nothing further — its overspend is already in `total_spent` — and
  never offsets another envelope's unspent room, so with $300.00 of room
  in one envelope and another $50.00 over, $300.00 is reserved, not
  $250.00. The figure is conservative: it assumes every envelope with
  room left is spent in full and that the month's funding is complete,
  and it goes negative when the plans outrun what is left.
  `safe_to_spend` itself is unchanged — still the ledger truth, and the
  closing value the next month's leftover line reads. Both fields are
  computed for any month asked for. Each envelope also carries `modified_seq`, ranking its
  last expense change within the month: a counter that rises every time
  a discretionary line in that envelope is added, edited, or deleted, so
  larger is more recent and `null` means untouched this month. It
  follows when the change was made, not the transaction date, and
  belongs to one budget month — paging reads that month's own values.
  The Safe-to-spend envelopes card sorts on it; the `categories` list
  itself stays in settings order, which the spending and edit forms
  still read. A category-less fund-funded expense carries its fund's
  name in the category slot — the fund itself says what the spend was
  for; rows carrying both keep the category name. A fund entry carries
  its fund's name and its source, and
  only `monthly_plan` and `top_up` rows are listed — exactly the set the
  `fund_contributions` headline subtracts, so the feed reconciles with the
  number above it: a `spend` drawdown would double-count its expense line,
  and hand-entered rows are balance restatements that never touched the
  headline. Having no `budget_month` column, fund entries scope by
  calendar month, the way the headline already does. Every activity row
  carries the fields its edit form pre-fills (category, fund, account,
  fixed flag, budget month, tax treatment, and the pending flag behind
  the feed's ⚠️), so a tap costs no GET-by-id
  round trip; an income row's drawn fund rides in the same `fund_id`
  slot a fund-funded expense uses; fund rows carry them null — they
  have no edit affordance.
  Fund-funded expenses stay out of `total_spent` and the envelope bars —
  they were paid from parked money, and the fund's drawdown already
  released the earmark — and `fund_contributions` is the month's automatic
  monthly-plan funding plus its one-time top-ups: money moved into a fund
  is parked, so it stops being spendable the moment it lands, and a
  release's negative contribution reads as spendable again.
  `rollover_assigned` sums the month's `rollover` entries — last
  month's leftover being given a job. It never joins the safe-to-spend
  subtraction, and rollover entries stay out of the feed: their
  visibility surfaces are the current month's leftover line on
  Safe-to-spend — the previous month's `safe_to_spend` minus this
  total — and the fund log.
  Reading the budget month applies
  the monthly-plan catch-up itself, so the headline never misses a
  contribution the funds list hasn't been asked for yet.
- `GET /api/budget-year` — the yearly plan-vs-actual report (`?year=`,
  default the current year): one row per month with `planned`
  (`annual_target / 12` from the spend plan effective for that month —
  the latest row on or before the month's end, so a mid-year revision
  splits the year instead of repricing January), `actual` (the month's
  lifestyle spend: only `funded_from='discretionary'` expense lines by
  their `budget_month` — a fund-funded one-off's lifestyle cost was
  incurred as the fund was saved, so its delivery-month draw stays out
  of the discipline numbers; Safe-to-spend keeps its own
  money-leaving-the-pool definition), `mandatory` and `discretionary`
  (actual split by the line's category flag — mandatory is the spend
  that can't be cut, discretionary everything else, uncategorized lines
  included, since a line only lands on the mandatory side by saying so;
  the two sum to actual), `fund_plan` (the calendar month's
  `'monthly_plan'` fund entries — the saving the plan budgets for),
  `variance` (planned − (actual + `fund_plan`), positive = under
  plan), `cumulative_variance`, the within-year running total,
  `fund_spent` (the month's `funded_from='fund'` expense lines by
  their `budget_month`), and the month's funds flow: `funds_in` (the
  calendar month's
  monthly-plan, top-up, and rollover fund entries — a release reads
  negative) and `funds_out` (the net of its `'spend'`-source entries,
  so a draw's compensating correction cancels and an edit or delete
  never distorts the flow). `planned` is the whole monthly plan, fund
  plans included, so the variance counts those contributions beside
  the envelope spending: a $6,500 monthly plan, $1,000 of it fund
  plans, with $6,000 spent from the envelopes is $500 over, where
  planned − actual alone would read $500 under every month. No other
  inflow joins it — a top-up or a rollover is a windfall or leftover
  being saved, and saving is never spending: counting it would read a
  saved bonus as a blown month, and would count the money twice once
  the fund is drawn as income and spent through the envelopes.
  `actual` + `fund_spent` is total spending, the rate guardrail's own
  composition; it is informational and never part of the variance. It
  is summed from expense lines rather than read off `funds_out`,
  because `funds_out` also nets the draws that became income rows.
  Hand-entered NULL-source restatements touch
  neither flow, and one response feeds both the plan-vs-actual table
  and the funds-flow table below it. Months outside data-start (the
  first logged expense's budget month, echoed as `data_start`) → the
  current month are entirely null — the app cannot distinguish "no
  data" from "spent nothing", so a partial year stays visibly partial —
  and the current month rides along flagged `provisional`, since it
  undercounts until it closes. Reading the report applies the
  monthly-plan catch-up, like the budget month, so the current month's
  automatic funding always lands in `funds_in`.
The funds slice:

- `GET /api/funds` — the active funds (sinking funds and goals: name, emoji,
  kind, target amount, target date, monthly plan), each with its latest
  balance from `fund_entry` and an auto-derived note ("needs $X / mo to
  finish by 2027-08", "$X / mo · ~Y yrs to target", "✓ fully funded — ready
  to spend", …). Notes are computed server-side from the fund's own numbers,
  never hand-typed, so they can't go stale; dates in notes stay ISO —
  display formatting is the frontend's job. Beside the note each fund
  carries `details`: the hand-typed context behind it — the estimates
  that set a target, the subscriptions a goal covers — returned exactly
  as stored, line breaks included, and null when none was typed. The
  two never mix: `note` is computed on every read and never stored,
  `details` is stored and never computed. Reading the funds applies the
  monthly plans lazily: with no scheduler in the stack, each active fund
  with a `monthly_plan` receives any missing contribution entries
  (`source = 'monthly_plan'`, one per 1st-of-month since its latest planned
  or hand-entered row) before the list is computed, idempotently — the
  append-only, derive-on-read pattern — and concurrency-safely: parallel
  first-of-month reads race the same catch-up on separate connections,
  and a partial unique index (one `monthly_plan` entry per fund per
  date) makes the losing insert a silent no-op, so the month is funded
  exactly once however many requests trigger it. The plan suspends at
  the target: each due month funds from the fund's balance as of that
  1st, the crossing month's contribution is capped at the remaining
  amount so the fund lands exactly on target, and months spent at
  target are forgiven
  rather than owed — a drawdown resumes funding from its own month
  forward at the normal pace, and a raised or cleared target resumes it
  from the next 1st (see `PUT /api/funds/{id}`). Months spent paused are
  forgiven the same way: a fund without a plan is skipped, and a plan
  set again funds from the next 1st. An open-ended fund (no target) has no
  finish line, and a goal's target date is a deadline, never a kill
  switch: a dated goal past its date keeps funding until it hits the
  target or its plan is paused.
- `POST /api/funds` — creates a fund. `kind` is derived, never sent: a
  blank `target_date` means a sinking fund, a set date means a goal; a
  blank `target_amount` is an open-ended fund (no finish line, so no
  progress percent — just a parked balance and a monthly plan). An
  optional `emoji` labels the fund like accounts and categories have.
  Optional `details` carry the hand-typed context: the whitespace around
  them is stripped, the line breaks inside are kept, and a blank value
  is stored as null.
  Creation appends a zero `fund_entry` dated today, the way a new account
  gets its first balance row — the anchor the monthly-plan catch-up dates
  its contributions from, even before any saved amount is posted.
- `POST /api/fund-entries` — appends a dated balance row for a fund
  (append-only, like `balance_entry`); the latest entry is the fund's
  balance and earlier rows are kept as history. Entries carry a `source`
  telling their kinds apart: `'spend'` for the drawdown behind a
  fund-funded expense, `'monthly_plan'` for an automatic contribution,
  null for the hand-entered rows this endpoint appends — invisible to
  the safe-to-spend formula by design, which is why the Funds & goals
  Correct balance action posts them: the tracker restates without the
  headline moving. Every `'spend'` entry the server writes — the draw on
  an expense or income create, the delta on a same-fund amount edit, the
  reversal and fresh draw on a changed funding source, the reversal on a
  delete — also carries `expense_id` or `income_id`, pointing back at the
  row behind it (migration 0021). Both are `ON DELETE SET NULL`: deleting
  the row keeps its entries as history and clears their link.
- `GET /api/fund-entries?month=YYYY-MM[&fund_id=][&unlinked=true]` — the
  fund log: that calendar month's entries (by `as_of_date`; `month`
  defaults to the current one), newest first, archived funds included.
  Each carries `id`, `fund` (`id`, `name`, `emoji`, `archived`),
  `as_of_date`, `source`, `delta` — the signed move from the fund's
  previous snapshot, which may sit in an earlier month; a fund's first
  entry moves it by its whole balance — `balance` after, and `link`:
  null, or the row behind a `'spend'` entry as `type` (`expense` /
  `income`), `id`, its current `label` (an expense's note, else its
  category, else "Expense"; an income's source title, else its note,
  else its source), and `kind`. The kind reads the entry against the
  row's other entries on the same fund: the first is the `draw`; a later
  one is an `edit` while the row still draws from this fund, a
  `reversal` once it has moved off it. Entries that move nothing — a new
  fund's opening $0, a restatement to the same balance — are skipped.
  Without `fund_id` the `monthly_plan` contributions are left out, since
  every fund gets one each month; with it they're included.
  `unlinked=true` narrows to the `'spend'` entries no row claims, for the
  backfill. A malformed `month` is a 422.
- `PUT /api/fund-entries/{id}/link` — backfills an existing entry's link:
  the body carries exactly one of `expense_id` or `income_id` (neither or
  both is a 422). The entry must be `source = 'spend'` (else 422, unknown
  entry 404), and the row must exist and draw from the entry's fund — an
  expense `funded_from = 'fund'` with that `fund_id`, an income with that
  `drawn_from_fund_id` (else 422). Relinking replaces the old link and
  clears the other column, so a matching mistake can be undone. No
  balance is ever touched. Returns the entry as the fund log reads it.
- `PUT /api/funds/{id}` — revises the fund's `name`, `emoji`,
  `target_amount`, `monthly_plan` and `details` in place — the fund row is a
  dimension, like a category rename, so its identity fields are mutable
  and the append-only entry history is never rewritten. The update is
  partial: every field is optional and only those the body carries are
  written, so a plan-only edit keeps the name and the target, and a
  rename keeps the fund funding. An explicit null emoji clears it; an
  omitted one keeps it. `details` follow the same rule: omitted, they
  stay as typed; an explicit null or a blank string clears them; anything
  else is stored with the whitespace around it stripped. They are as
  inert as a rename — a details edit settles nothing and appends no
  entry. A `target_amount` is positive, as on create; an
  explicit null makes the fund open-ended, and an omitted one keeps the
  stored target. The balance already parked stays where it is: a target
  lowered below it reads "✓ fully funded — ready to spend" and releases
  nothing. A target that moves away — a higher one, or none — never
  funds the months already past: the monthly-plan catch-up reads the
  target each time it runs, so the months the fund sat at the old target
  would otherwise all read as owed. The contributions still due under
  the old target land first, then a zero-contribution, null-source
  `fund_entry` dated today restates the balance as the schedule's new
  anchor, and funding resumes on the next 1st. That entry moves nothing,
  so the fund log skips it and safe-to-spend never hears of it; like any
  entry, it is the fund's latest, so a top-up can no longer be dated
  before it. A lowered or unchanged target appends nothing. A revised
  plan is settled the same way, since the catch-up reads the plan each
  time it runs too: the contributions still due land at the old plan
  before the new one is written, and the new plan applies from the next
  1st — a plan revised on a 1st funds that month at the old amount. A
  null plan
  (0 is normalized to NULL, so "$0 / mo" never renders) pauses funding
  without archiving: the contributions due before the pause land first,
  then the balance stays parked and the fund drops out of
  the monthly catch-up until a new plan is set. Setting one never funds
  the paused months: the schedule's anchor stood still while the fund
  was out of the catch-up, so every 1st since would otherwise read as
  owed. The same restatement entry re-anchors the schedule today, and
  funding resumes on the next 1st — a plan set on a 1st starts the
  month after. A save that resumes the plan and moves the target away
  appends the one entry; revising a plan that is already funding, or
  re-saving a paused one, appends no restatement. A blank name, a zero or
  negative target, or a negative plan is a 422; an unknown fund is a 404.
- `POST /api/funds/{id}/top-up` — a one-time move between the month's
  safe-to-spend and the fund, the one-off sibling of the automatic
  monthly contribution: appends a `fund_entry` with the delta as its
  contribution and `source = 'top_up'`, the new balance computed
  server-side from the latest entry — nobody types an absolute figure.
  A positive amount parks money (the headline falls the moment it
  lands); a negative amount is a partial release, raising the headline
  back. A release may not exceed the fund's balance (a 422, the mirror
  of the overdraw guard on fund-funded expenses) — but a top-up beyond
  the month's remaining safe-to-spend is allowed, like overspending is
  everywhere else. An optional `source` switches the entry's kind:
  `'top_up'` (the default) or `'rollover'`, which assigns last month's
  leftover — the contribution is recorded identically, but the
  headline, the activity feed, and the budget-year transfers line all
  filter on `('monthly_plan', 'top_up')`, so the current month is never
  charged for money the old month already earned; any other value is
  a 422. An optional `as_of_date` (default today) lands the move in
  the calendar month it belongs to — the headline, the feed, and the
  budget-year transfers line all scope fund entries by calendar month,
  so a park recorded late charges its own month and a release dated into
  a coming month credits that month's headline, not today's. The date
  may not precede the fund's latest entry (a 422): entries snapshot
  absolute balances resolved newest-first, so a mid-chain insert
  would silently drop out of the fund's balance. Due monthly-plan
  contributions through the date are applied before the entry lands,
  so a move dated on a 1st can never swallow that month's planned
  contribution. A zero amount or an archived fund is a 422; an
  unknown fund is a 404.
- `POST /api/funds/{id}/archive` — soft remove, like envelope
  archiving: flips `fund.active` to 0 so the fund drops out of the
  funds list, the dashboard parked total, and the safe-to-spend
  "Funded from" options, and appends a final zeroing `fund_entry`
  (balance 0, dated at archive time; skipped when the balance is
  already zero, so archiving twice appends nothing). The zeroing entry
  is a release like any other — `source` `'top_up'`, `contribution`
  the whole balance negated — so the archive month's
  `fund_contributions` falls and its `safe_to_spend` rises by what was
  still parked, the entry joins the activity feed and the budget-year
  transfers line, and any query summing `fund_entry` stays honest
  without joining on `fund.active`. The whole balance comes back
  whatever funded it: to retire a hand-entered balance that never
  trimmed safe-to-spend without crediting the headline, restate it to
  0 via `POST /api/fund-entries` first. No hard delete — past expense
  lines keep their `fund_id` and the contribution history survives.

The config slice (the one input source for the Plan engines):

- `GET /api/assumptions` / `GET /api/spend-plan` — the effective
  planning config: the latest effective-dated row on or before today
  wins, ties break by insertion order, and future-dated rows can be
  staged without taking effect early. `null` until a row exists. The
  assumptions row carries the rates the Plan engines read — `return_pct`
  and `inflation_pct`, plus the optional `eth_growth_pct` and
  `staking_yield_pct`, where null means "don't model it" rather than
  zero: no ETH rate of its own, no staking income.
- `GET /api/social-security` — the same rule resolved per person
  (`you` first, then `spouse`).
- `GET /api/tax-params` — every tax year ascending, with
  `ordinary_brackets` and `state_brackets` parsed into typed
  `{rate, upto}` pairs. `state_treatment` is one of `CA_ordinary` (the
  state taxes ordinary income and realized gains alike, walked up
  `state_brackets` from `state_std_deduction`, less a flat
  `state_exemption_credit`) or `NONE` (no state income tax); anything
  else is a 422 on write. The three state columns are nullable: null
  means no schedule entered — the engines charge nothing and the
  sourcing and forecast responses flag it — not a zero-rate state.
- `POST /api/assumptions` / `/api/spend-plan` / `/api/social-security` —
  appends a new effective-dated row; config rows are never updated, so
  every raise, cut, and revised estimate stays queryable history. The
  spend plan also carries an optional `drawdown_start` — the date real
  drawdown begins, set once and usually staged ahead, which gates the
  guardrails' readiness-vs-live status and the initial-rate stamp —
  and an `anchor_mode` that says whether that stamp happens at all:
  `stamp_at_drawdown` (the default, and what every plan saved before
  the field existed reads as) or `fixed`, which keeps the entered
  `initial_rate` for good. The bridge guardrail's settings ride on the
  same row: `floor_annual`, the spending the household cannot go below
  (optional — null means the mandatory envelopes' planned amounts × 12
  stand in), and the two coverage thresholds `bridge_cut_coverage`
  (default 1.00) and `bridge_raise_coverage` (default 1.50). All three
  must be positive and the cut threshold may not exceed the raise
  threshold; anything else is a 422 that writes nothing. A POST is a
  whole row: a field left out takes its default, so a client revising
  one value resends the rest.
- `POST /api/tax-params` — loads a new tax year (a duplicate year is a
  409). `PUT /api/tax-params/{year}` revises that year in place —
  `tax_param` is keyed by year, the one config table that replaces
  rather than appends.
- `GET /api/mortgage` — the mortgage's terms on the same effective-dated
  rule (`null` until entered), plus a `derived` block solved from them
  and the linked account's newest ledger balance: the balance and its
  date, `remaining_months` and `remaining_interest`, `payoff_date` (the
  first of the month the last payment lands in) and `payoff_age` from
  the same sanitized birthdate the other planners use, `months_saved`
  and `interest_saved` against the P&I-only schedule, and
  `payment_real_at_payoff` — P&I plus extra deflated by the inflation
  assumption. Escrow is stored but never amortized: property tax and
  insurance pay down no principal and keep running after payoff, so
  folding them in would both shorten the schedule and overstate the
  relief. `derived` is `null` when the account has no balance yet or the
  payment cannot cover one month's interest; `months_saved` alone is
  `null` when P&I would never amortize, there being no baseline to
  measure against. No maturity date is stored — any date typed by hand
  goes stale the moment the extra payment changes. The same terms feed
  `GET /api/forecast`, `GET /api/forecast/max-affordable` and the
  bridge block of `GET /api/guardrails`, which charge P&I plus extra
  as a fixed nominal payment that erodes with inflation and ends at
  `payoff_date`.
- `POST /api/mortgage` — appends a revision, so a refinance and every
  change to the extra payment stay queryable. The linked account must
  exist (404) and be an active liability (422); a negative rate, a
  non-positive P&I, or negative extra or escrow is a 422. `annual_rate`
  is a fraction (`0.03`), and the money columns stay dollars rather than
  the ledger's integer cents — config rows are projection inputs, not
  append-only chains that must sum exactly.
- `GET /api/spend-bands` — the age-banded spend schedule: the latest
  version effective on or before today (same-day re-saves win by
  insertion order, future-dated versions stay staged), returned as its
  band rows ordered by start year — inclusive calendar-year ranges in
  today's dollars, a null `end_year` meaning open-ended, each carrying
  the note that keeps the plan re-readable months later. An empty list
  means no schedule: unconfigured and cleared read the same, since both
  mean flat spending at the plan's `annual_target`.
- `POST /api/spend-bands` — appends a whole schedule version
  atomically: a version row plus its band rows, so two same-day saves
  stay distinct and an empty `bands` list is the persistent "back to
  flat". Overlapping bands are rejected naming both rows ("bands
  2031-2040 and 2035+ overlap" — ends are inclusive, so adjacency is
  legal), as are a band ending before it starts, negative amounts,
  bands entirely in the past (a band that merely *started* in the past
  keeps covering this year as the schedule ages forward), and starts
  beyond the age-100 horizon; a rejected save writes nothing, not even
  the version row.

The guardrails slice (the first Plan engine):

- `GET /api/guardrails` — the Guyton-Klinger evaluation: the withdrawal
  rate (spend ÷ the latest month's investable total, every
  `is_investable` account), the guardrails at the stored at-retirement
  `initial_rate` × (1 ± the configured band), the zone (`cut` above the
  upper rail, `raise` below the lower, else `hold` — the ±band is the
  trigger, the ~10% change is the response, never a reset to the band),
  the raise/cut trigger portfolios, and the 4% rate as a sanity
  ceiling, not a binding rule. Guardrails are a *monitoring* tool, so
  the default tested spend is the trailing twelve complete months of
  actual spending — discretionary lines plus fund outflows, never fund
  contributions (outflows are the realisation of the plan the
  contributions describe; counting both would double-count), and
  funding source is deliberately ignored so the measure stays
  continuous when spending shifts from a pre-funded cash buffer to
  portfolio sales, where literal withdrawals would read 0% and then
  spike. With three to eleven complete months of history the figure
  is annualized instead — the spending over those months ÷ months ×
  12, same composition, counted from the first logged expense's month
  so a quiet month inside the window is a month of zero — because a
  plan five months in and spending well above its target must not
  read as on target for another seven. One large fund-paid purchase
  carries a short window: four months at $8,000 and one at $26,000
  annualize to $139,200, an honest reading of money that left, and it
  fades as the window fills. Below three complete months the plan's
  `annual_target` stands in, one or two months times twelve being too
  noisy to act on; `spend_source` (`actual` / `annualized` / `target`
  / `what_if`) and `spend_months` label the figure so a short window
  is never dressed up as a year of data. `?spend=` evaluates a what-if
  level. The denominator excludes non-investable cash on purpose:
  sinking-fund balances are earmarked obligations, not retirement
  assets, so a buffer set aside for near-term spending never counts as
  backing that spending — and the raise/cut triggers (spend ÷ rail)
  now drift as actual spending moves, damped by the trailing window
  and expected rather than a bug. The spend plan's effective-dated
  `drawdown_start` (set once, usually staged ahead) marks when real
  drawdown begins: before it the zone is a readiness metric, and the
  first read on or after the date appends a stamped plan row whose
  `initial_rate` is the actual rate *as of that date* — its numerator
  resolved like the reading's, so a stamp that lands with three to
  eleven months of history uses the annualized figure — deterministic
  however late the server first looks, effective the day it lands so
  it out-resolves the row that scheduled it, exactly once, with a
  later hand revision always winning. The stamp copies every other
  setting from the row it replaces, so it moves the anchor and nothing
  else. It also forgives the run-up to drawdown: a portfolio that fell
  on the way there recentres the band on the worse rate (a 4% anchor
  stamped at 6% reads `hold` anywhere from 4.8% to 7.2%). A plan whose
  `anchor_mode` is `fixed` therefore never stamps — the entered rate
  is the anchor for good. Either way the response says where the
  anchor came from: `anchor_mode`, `entered_rate` (the hand-set rate)
  and `stamped_rate` (the rate a stamp put in force, null unless a
  stamp is the row in force), beside `initial_rate`, the one the band
  is centred on. `null` until a spend plan with an initial rate and at
  least one balance month exist.

  The response's `bridge` block is a second guardrail, for the
  question the rate cannot answer before the retirement accounts
  unlock: does the money reachable today last until they do? The rate's
  denominator counts locked money, so a plan can read `hold` while its
  accessible share is on course to empty before the gate opens.
  `accessible` is the opposite of `investable` on both counts: it
  leaves out every account with an `access_age`, and it counts cash —
  active asset accounts of kind `cash` or `cash_plus` — beside the
  ungated withdrawal tiers, each account at its newest balance. The
  bridge is a liquidity measure, so the earmarked cash that
  `investable` excludes belongs here. `first_unlock_age` is the
  forecast's own (the earliest gate on the caller's age axis), and
  `unlock_year` is the calendar year the forecast first draws that
  bucket; `years_to_unlock` counts the years before it, the current
  one by its months not yet complete. `need` is the spending due over
  those years at zero real growth: each year takes its amount from the
  saved spend bands, falling back to `annual_target`, so a cost the
  schedule dates into the future is counted now instead of once it has
  been paid for a year; the current year is prorated by its remaining
  months, so the need shrinks month by month instead of dropping a
  year's spending every 1 January. Income is deliberately not netted
  off, the stance the rate takes on funding source. `coverage` is
  `accessible ÷ need`. It is also reported at the floor — `floor` is
  the plan's `floor_annual`, or the mandatory envelopes' planned
  amounts × 12 when none was entered, `floor_source` (`plan` /
  `mandatory`) says which, and `floor_need` and `floor_coverage` are
  the same measure at that flat level; all null when there is no
  floor. `zone` is `cut` below the plan's `cut_coverage`, `raise`
  above its `raise_coverage`, `hold` between (on a threshold holds),
  and `floor_short` whenever `accessible` is under `floor_need` — a
  fourth state, because a spending cut no longer fixes that and income
  or an early-access method is the only lever left. `raise_trigger`,
  `cut_trigger` and `floor_trigger` are the accessible-asset levels
  where the zone flips, and `trigger_year` names the only year they
  hold for: the need falls every year as the unlock approaches, so a
  trigger is never a permanent safe level. `?spend=` reads here as it
  does in the forecast — live at this overall level — scaling every
  banded year by `spend ÷ annual_target`; the floor does not move.
  With mortgage terms and an inflation assumption on file, `need` and
  `floor_need` charge the mortgage as `GET /api/forecast` does — a
  fixed nominal payment whose share of each year's level is deflated
  for that year and ends at the payoff, under the same rule about
  which levels contain it — and `mortgage_adjustment`
  (`monthly_payment`, `payoff_date`, `inflation_pct`) says so; it is
  null when the model was not applied, including when no assumptions
  row exists, since the bridge never borrows a default rate. The
  floor is a level that contains the payment, whichever source it
  came from. A what-if `?spend=` scales everything else, never the
  payment.
  `bridge` is null when no account is gated, once the first gate has
  opened, and while no spending is due before it. `binding` names
  whichever guardrail reads stricter (`rate` or `bridge`, with
  `floor_short` over `cut` over `hold` over `raise`), and is null when
  they agree or there is no bridge — room to raise on one measure is
  not room to raise.

The sourcing slice (the second Plan engine):

- `GET /api/sourcing` — the tax-aware withdrawal waterfall: target net
  spend minus non-portfolio income leaves a gap, filled from ETH to
  exhaustion — tax-free inside the 0% long-term-capital-gains headroom
  (the ceiling minus taxable ordinary income, plus whatever standard
  deduction that income left unused — the 0% bracket is a
  taxable-income threshold — converted to sale proceeds through each
  bucket's gain fraction), then at 15% on the
  gain portion, so unwinding the concentration outranks the tax saving
  — then taxable brokerage (leftover headroom first, then 15% on the
  gain portion), then the 401(k) with
  ordinary-income treatment (the unused standard deduction shelters the
  first dollars, then a walk up the year's brackets), then HSAs, which
  come out whole — no gain to realize, no ordinary income to stack.
  Each bucket is gated by its own `access_age`, whatever its tax
  treatment: a locked bucket draws nothing, reports `locked until age
  N`, and leaves the 0% headroom intact for the buckets behind it.
  Accounts group into buckets by `withdrawal_priority` and by whatever
  else decides their answer — tax treatment, gate age, and, where there
  is a gate, their owner; a tier that splits names each bucket for the
  part that differs (`401(k) · you`, `401(k) · spouse`). Each account
  contributes its newest balance row from any month and its basis
  from open tax lots, falling back to the newest balance row that
  recorded a `cost_basis` — rarely the same row, since basis is annual
  and balances are monthly — then to zero. Between snapshots the basis
  is stale against a grown balance, which overstates the gain and the
  tax: the conservative direction for a forecast. Non-portfolio income
  reduces the gap before any bucket is sold: Social Security past its
  start age, and staking as the assumptions row's `staking_yield_pct`
  applied to the ETH bucket's balance — the income tracks the stake it
  is paid on, and a null yield models none. Staking is ordinary
  income, so it is taxed in the year it lands — sheltered by the
  standard deduction, then walked up the year's brackets — and only
  its after-tax amount fills the gap; the response reports that charge
  as `ordinary_tax`, so `target_net − income + ordinary_tax = gap`, and
  the same taxable figure is what shrinks the 0% headroom. The state
  walks the same income up its own table under the year's
  `state_treatment` — `CA_ordinary` taxes ordinary income and realized
  gains alike, from the state's own smaller `state_std_deduction`, less
  the flat `state_exemption_credit`, which comes off the year's first
  state tax in order: the reward, then the draws — and `ordinary_tax`
  splits into `federal_ordinary_tax` and `state_ordinary_tax`. `?age=` is *your*
  age, defaulting to the one derived
  from the backend's sanitized `BIRTHDATE` constant (January 1, 1988 —
  deliberately not a real birthday; no birthdate lives in the schema);
  your spouse's age slides with it, three years behind per the
  companion `SPOUSE_BIRTHDATE` constant, so one axis carries both
  people's gates. Each step also reports its bucket's `access_age` —
  its owner's own, not one shifted onto your axis. `?spend=` tests a
  what-if level
  (it also stands in for
  a missing spend plan). Each step reports gross, tax, net, and any
  gate note — and `tax` split into `federal_tax` and `state_tax`, since
  a sale the federal 0% bracket covers still owes the state: every draw
  is grossed up for both legs at once, each from its own position in
  its own table (the state's walk already counts the gains sold ahead
  of a 401(k) draw; the federal ordinary walk never sees gains). Whatever
  the waterfall cannot deliver comes back as
  `shortfall` — never a naive 4%-per-bucket draw. Null until a tax
  year, a balance, and a spend target exist. A null in the tax config
  is a legitimate engine default, not an error — but each one removes
  a whole effect from the answer in the flattering direction, so
  `warnings` names every effect the config leaves out:
  `ordinary_income_untaxed` when the tax year's `ordinary_brackets`
  is null or empty (every 401(k) dollar and all staking income come
  out untaxed), `state_tax_not_modelled` when `state_treatment` is
  `CA_ordinary` but `state_brackets` is null or empty (every draw and
  reward owes the state nothing; a `NONE` state needs no schedule and
  raises no flag), and `staking_income_not_modelled` when the
  assumptions row's `staking_yield_pct` is null (`staking_income` is
  `0.0` because nothing models it, not because the stack earns
  nothing). Empty when the plan is complete, federal brackets first,
  then the state, then the income. Deliberately one-pass in v1: no
  NIIT, no per-bucket state exemption (Treasury interest is
  state-exempt, but no bucket says so yet), and Social Security
  reduces the gap without counting as ordinary income.

The forecast slice (the third Plan engine):

- `GET /api/forecast` — the year-by-year longevity simulation, from
  the birthdate-derived current age to 100 in today's dollars. Each
  year records its opening balances first — that year's January 1,
  since the birthdate is January 1, so the first point is today's
  actual balances — then the buckets grow by the real
  rate (return − inflation) — except the ETH bucket, which grows at
  its own nominal rate minus inflation when the assumptions row's
  `eth_growth_pct` is set (null keeps it on the blended rate) —
  Social Security (per person, from that
  person's start age) and staking income (`staking_yield_pct` on that
  year's staked balance, so it decays as the stack is drawn down and
  stops when the stack does — credited after the ordinary tax it owes
  in the year it lands) reduce the year's need, and the remainder
  is withdrawn
  through the sourcing waterfall — the 0% LTCG headroom, the
  gross-ups, and each bucket's own access gate apply every simulated
  year. Growth is
  all gain (basis stays put); sales reduce basis pro-rata. Spend
  defaults to the plan's annual target, the rates to the assumptions
  row, and Social Security to the stored rows; `?spend=`,
  `?return_pct=`, `?inflation_pct=`, `?eth_growth_pct=`,
  `?staking_yield_pct=`, `?ss_you=`, `?ss_spouse=`, and
  `?ss_start=` override each transiently — the Forecast screen's
  sliders never persist. The response carries the resolved inputs
  (including the derived `start_age`),
  the per-bucket series with each year's SS income, the run-out age
  (the first unmeetable year; null when the money lasts), the age-100
  balance — that year's opening balance too, so the headline is
  exactly the series' last point — and the sensitivity table: whole percentages of the
  latest month's net worth from 2% to 6% — the 4% rule of thumb dead
  center — rounded to the nearest $1,000 and each simulated at the
  same assumptions. The current tax year's parameters — the state
  schedule included — apply to every
  simulated year; null until a tax year, balances, a spend target,
  and return/inflation figures exist. `warnings` carries the same
  codes as `GET /api/sourcing` — `ordinary_income_untaxed` for a
  null or empty bracket table, `state_tax_not_modelled` for a
  `CA_ordinary` year with no state brackets,
  `staking_income_not_modelled` for a
  null staking yield — read against the *resolved* inputs, so a
  `?staking_yield_pct=` override clears the staking one because the
  run it describes models the income. Every simulated year inherits
  the same defaults, so a green verdict funded by untaxed 401(k)
  decades is flagged rather than passed through.
  Planned one-off purchases ride along as repeated
  `purchase=year:amount[:ongoing_delta]` params
  (`?purchase=2036:800000&purchase=2041:70000:9000`): each lump lands
  on its year's target inside the same waterfall — so the 0%
  headroom, the gross-up, and the access gates meet the lumpy year
  instead of an amortized smear — and the optional third field raises
  annual spend from that year on (both amounts may be negative: a
  sale, a cost that ends). Years map through the birthdate-derived
  age; malformed, past, or beyond-100 purchases are 422s. The
  response echoes the resolved `purchases`, reports `unaffordable`
  years — a lump the year couldn't deliver is *an unaffordable
  purchase*, not a run-out: the year re-sources without it, the
  verdict stays green, and `(year, age, short)` says how far it
  missed — and carries `baseline` (the no-purchase run-out age,
  age-100 balance, and series, so one call prices the purchases) plus
  `purchase_costs`, one row per purchase simulated with just that one
  dropped. The sensitivity rows simulate with the purchases, like
  every other resolved override. Purchases are transient what-ifs —
  nothing persists. The saved spend-band schedule applies by default:
  each simulated year spends its covering band's amount and uncovered
  years fall back to the resolved spend, compiled in the API layer to
  zero-amount ongoing deltas so the engine never changes and
  `unaffordable[]` semantics are untouched. `?spend=` on its own
  means "live at this overall level", the sensitivity table's own
  reading: the saved schedule scales by spend over the plan's
  `annual_target` — so a schedule covering every year can't swallow
  the override — and the echoed `bands` are the scaled ones actually
  simulated (`GET /api/spend-bands` stays the only source for the
  saved amounts; with no spend plan there is no ratio and the bands
  stand as saved). Beside an explicit `band=` the amounts are literal
  and `spend` is just the level outside the bands. Repeated
  `band=start_year:end_year:amount` params (an empty end year =
  open-ended) replace the saved schedule wholesale — a lone empty
  `band=` means explicitly flat — under exactly the validation a save
  gets; the response echoes the resolved `bands`, which stay out of
  `purchases[]` and `purchase_costs[]`, and the baseline and cost rows
  keep the schedule while dropping purchases, so a purchase is priced
  against the banded plan. Sensitivity rows scale the whole schedule
  to each level — the baseline at the level, every band at level over
  the resolved spend — so the 2–6% axis keeps meaning "living at this
  overall level" even when the schedule covers every year.
  Spend levels are in today's dollars, and one part of them is not a
  today's-dollar cost: the mortgage's P&I plus extra principal is
  fixed in nominal dollars, so it is worth less every year and stops
  at the payoff. With mortgage terms on file (`GET /api/mortgage`
  with a `derived` block and payments left to make) each simulated
  year is charged `max(0, level − 12 × payment)` plus that year's
  payments deflated by the resolved `inflation_pct` for the whole
  years elapsed: twelve payments in every year before the payoff
  year, the months up to the payoff plus the final stub in the payoff
  year, nothing after. With made-up numbers, a $2,000 payment inside
  a $60,000 level at 3% costs $60,000 this year, about $53,858 ten
  years on ($36,000 + $24,000 ÷ 1.03¹⁰), and $36,000 once the loan is
  gone. Escrow is never part of the payment: it tracks prices and
  survives the payoff, so it stays in the rest. Which levels contain
  the payment is one rule: the resolved spend and any band that
  starts before the payoff year do — they were written while the
  mortgage was running — and a band that starts in the payoff year or
  later is charged exactly as entered, because it was written with
  the mortgage gone and taking the payment out again would count the
  payoff twice. The rule reads the band's start year, so when a
  change to the mortgage terms moves the payoff across a band's
  start, that band needs a look. `?spend=` and the sensitivity levels
  scale everything else, never the payment, and a level below the
  payment floors the rest at zero. `mortgage_adjustment` carries
  `monthly_payment`, `payoff_date` and the `inflation_pct` used, and
  is null when the model was not applied — no terms, no balance on
  the linked account, a payment that never amortizes, or a loan
  already at zero, after which every level is read as entered and
  the target should no longer include the payment. The echoed `bands`
  stay the amounts as entered.
- `GET /api/forecast/max-affordable` — the solver behind "how much
  can I afford in year N?": a binary search to $1,000 over the same
  simulation, under the same transient overrides and fixed
  `purchase=` params (`?year=2036&last_to_age=95&purchase=2041:70000`
  answers "given the car in 2041, how much house in 2036?"). The
  default criterion is never running out; `last_to_age=` relaxes it
  to a target age and `min_balance_at_100=` adds a terminal floor.
  The response carries `max_amount`, the outcome at that ceiling, and
  `binding_constraint` — `purchase_year_liquidity` when the buckets
  reachable that year are the cap (before the gates open, the taxable
  bridge; a later year can raise the ceiling) versus `longevity` when the plan
  fails downstream. Read-only like every planner endpoint: a solve is
  a pure computation, so it stays a GET. Null until the forecast's
  prerequisites exist. The solve runs against the banded plan: the
  saved spend-band schedule applies by default — scaled by a lone
  `?spend=` exactly as the forecast scales it — and the same `band=`
  override rides along beside the fixed `purchase=` params. The
  mortgage is charged as the forecast charges it, and the response
  carries the same `mortgage_adjustment`.
