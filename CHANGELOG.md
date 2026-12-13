# Changelog

Newest first. Each entry says what changed and why it was worth
changing; the version it names is the one in the README header and
in `GET /api/health`.

v3.33.0 — Funds and goals carry free-text notes. A fund held only
numbers, so the context behind them lived somewhere else: the
contractor estimates that set a home-project fund's target, or the
list of subscriptions a goal pays for, which is what its target has to
be checked against. Each fund now has an optional `details` text, kept
apart from `note` — the progress string that #15 made derived so it
could never go stale. `note` is still computed from the fund's numbers
on every read and never stored; `details` is stored and never
computed. Migration 0025 adds the nullable column and backfills
nothing. `GET /api/funds` returns `details` beside the note, exactly
as stored. `POST /api/funds` takes it optionally, and
`PUT /api/funds/{id}` revises it under the partial-update rules the
other fields follow: omitted, it stays as typed; an explicit null or a
blank string clears it; anything else is stored with the whitespace
around it stripped and the line breaks inside kept, so a list stays a
list. A details edit is as inert as a rename — it settles no plan and
appends no entry. On Funds & goals both the **+ New fund or goal**
form and a fund's Edit form gain a multi-line Notes textarea. The card
shows the text only when a fund has any, behind a collapsed **Notes**
disclosure, so a long list never stretches the card and a fund without
notes looks as it did. It is a native disclosure — it opens on a tap,
on iOS as on a desktop — and opening it, or tapping into the text to
copy a figure, never selects the card.

v3.32.0 — The forecast and the bridge guardrail charge the mortgage
as the fixed payment it is. Both run in today's dollars and hold a
spend level flat in them, which is right for groceries and wrong for
a fixed-rate mortgage: P&I plus extra principal never rises, so its
real cost falls every year with inflation, and it stops at the
payoff. A level that includes the payment therefore overstated
spending twice over — every year charged the payment at today's
value, and, unless a band stepped spending down by hand, it kept
being charged after it ended. With made-up numbers, a $2,000.00
payment at 3% inflation is worth about $1,107.00 a month twenty
years on. With mortgage terms on file — a balance on the linked
account and payments left to make — each year is now charged
`max(0, level − 12 × payment)` plus that year's payments deflated by
the inflation assumption for the whole years elapsed: twelve payments
before the payoff year, the months up to the payoff plus the final
stub in it, nothing after. A $60,000.00 level holding that payment
costs $60,000.00 this year, about $53,858.00 ten years on and
$36,000.00 once the loan is gone. Escrow is never part of the
payment: it tracks prices and survives the payoff. Which levels
contain the payment is one rule, with no setting: the target, the
bridge's floor, and any band that starts before the payoff year do,
since they were written while the mortgage was running; a band that
starts in the payoff year or later is charged exactly as entered,
because it was written with the mortgage gone and taking the payment
out again would count the payoff twice. So a schedule that already
steps down at the payoff needs no edit. The rule reads the band's
start year — when a change to the mortgage terms moves the payoff
across a band's start, that band needs a look — and once the balance
reaches zero the model switches off and every level is read as
entered, so the target and the floor should drop the payment then.
`GET /api/forecast`, its sensitivity rows and
`GET /api/forecast/max-affordable` apply it with the resolved
inflation, so the what-if slider drives the erosion; the bridge's
`need` and `floor_need` apply it with the assumptions row, and not at
all without one. A what-if `?spend=` scales everything else, never
the payment. All three responses carry `mortgage_adjustment` —
`monthly_payment`, `payoff_date`, `inflation_pct` — null when the
model was not applied, so a number is never read under the wrong
assumption. A consequence worth knowing: a higher inflation
assumption is no longer purely conservative, since it lowers the real
return but erodes the payment faster. The amortization also reports
its `final_payment`, the stub the payoff year's sum needs. No screen
changes; the Forecast's step-chart and the Spend schedule rows still
show each level as entered.

v3.31.0 — Three spending readings say what they mean. One rule runs
through the first and the third: saving is never spending, and money
counts once, when it leaves the household. First, the Budget report
compared the whole plan against part of the spending. Since v3.19.0
made `actual` lifestyle-only, a purchase saved for over years no
longer lands in its delivery month — but `planned` is still the whole
`annual_target / 12`, which also budgets for the monthly fund plans,
so a household with a $6,500.00 monthly plan, $1,000.00 of it fund
plans, that spent $6,000.00 from its envelopes read $500.00 under
plan every month when it was $500.00 over. `GET /api/budget-year` now
carries `fund_plan`, the calendar month's `'monthly_plan'` fund
entries, and `variance` and `cumulative_variance` compare `planned`
against `actual` plus it. Every other inflow stays out: a top-up or a
rollover is a windfall or leftover being saved, and counting it would
read a saved $10,000.00 bonus as $10,000.00 of spending, then count
the money a second time once the fund is drawn as income and spent
through the envelopes. `actual`, `mandatory` and `discretionary` keep
their definitions, so a delivery-month draw still stays out of the
monthly variance, and the Funds flow table is unchanged. The table
gains a Fund plan column beside the variance, so the sum can be
checked across the row, and the Dashboard's Budget report card
follows, since it reads the cumulative variance. The rows also carry
`fund_spent`, the month's fund-paid expense lines, and under the
table the report now says what was spent in total: "Total spent
through Jun: $31,650.00 · planned $32,000.00 (4 months)", envelope
spending plus fund-paid purchases through the last complete month,
beside the plan for the same months. It is the rate guardrail's
composition, informational rather than a second variance, and summed
from expense lines instead of `funds_out`, which also nets the draws
that became income rows. Second, the Dashboard's Spend guardrail card
mixed two measures: with the bridge binding it took its status from
the bridge but kept the withdrawal rate as its number and marked the
rate gauge, so a rate inside its band sat in the green segment under
a cut verdict. When `binding` is `bridge` the card is now the
bridge's throughout — the number is its coverage ("0.92×", labeled
"bridge coverage"), and the gauge is a coverage gauge with
`cut_coverage` and `raise_coverage` on the zone boundaries and the
marker at `coverage`; an uncovered floor reads the same way, and
otherwise the card is unchanged. Third, the rate guardrail ignored
the actuals it had: until twelve complete months existed the
numerator was `annual_target`, so a plan five months in and spending
well above its target read as on target for another seven — the
period right after retiring, when the reading matters most. With
three to eleven complete months the numerator is now the spending
over those months ÷ months × 12, same composition (envelope spending
plus fund-paid spending, never contributions), `spend_source` reports
`annualized`, and the Guardrails screen says "annualized from 5 of 12
months". Below three months the target still stands in — one or two
months times twelve is too noisy to act on — and with twelve or more
nothing changes. A known consequence: one large fund-paid purchase
carries a short window, so four months at $8,000.00 and one at
$26,000.00 annualize to $139,200.00, against $96,000.00 without it;
that is an honest reading of money that left, and it fades as the
window fills. The drawdown stamp resolves its numerator the same way,
so a stamp that lands with three to eleven months of history uses the
annualized figure where it used the target. The bridge guardrail's
`need` is untouched: it is summed from the plan, never from actuals
(issue #233).

v3.30.0 — Guardrails gain a second, bridge guardrail, and the anchor
can stay where it was entered. The rate guardrail asks whether total
spending is sustainable against the investable portfolio, but for an
early retiree that is the second question. The first is whether the
money reachable today lasts until the retirement accounts unlock, and
the rate could not see it: its denominator counts locked money, so a
plan could read `hold` while its accessible share was on course to
empty before the gate opened, and its numerator looks backward, so a
cost the spend bands date into the future stayed invisible until it
had been paid for a year. `GET /api/guardrails` now carries a `bridge`
block, null when no account is gated or the first gate has opened.
`accessible` is every ungated withdrawal tier plus cash (accounts of
kind `cash` or `cash_plus`), each at its newest balance — the cash
`investable` leaves out on purpose counts here, since the bridge is a
liquidity measure. `need` is the spending due from now through the
last year before the unlock, on the forecast's year axis, at zero real
growth: each year takes its amount from the saved spend bands, falling
back to `annual_target`, and the current year counts only its months
not yet complete. `coverage` is `accessible ÷ need`, reported at the
plan and at a floor — the plan's new `floor_annual`, or the mandatory
envelopes' planned amounts × 12 when none is entered. The zone is
`raise`, `hold`, or `cut` against two new plan thresholds
(`bridge_raise_coverage` 1.50 and `bridge_cut_coverage` 1.00 by
default), plus `floor_short` when even the floor is not covered: a
spending cut no longer fixes that, and income or an early-access
method is the only lever. With made-up numbers, $850,000.00 reachable
against 9.25 years of a $70,000.00 plan covers the bridge 1.31×, which
holds; the same assets against a $100,000.00 plan cover it 0.92×,
which cuts. The trigger amounts name the accessible-asset level where
each zone flips and carry `trigger_year`, because the need falls every
year and a trigger is never a permanent safe level. `?spend=` scales
the banded years as it does in the forecast, and `binding` names
whichever guardrail reads stricter. The Guardrails screen shows the
bridge in its own card under the rate, with its triggers, the
this-year-only note, and a Binding badge on the stricter of the two;
the Dashboard's Spend guardrail card shows the worse zone. Separately,
the spend plan gains `anchor_mode`. Since v3.6.0 the first read on or
after `drawdown_start` has replaced `initial_rate` with the actual
rate as of that date, which forgives the run-up to drawdown: a 4%
anchor stamped at 6% reads `hold` anywhere from 4.8% to 7.2%. `fixed`
keeps the entered rate for good; `stamp_at_drawdown` keeps the stamp,
and the response now reports `entered_rate` and `stamped_rate` beside
`initial_rate` so a stamp that loosened the band is visible. The
Assumptions card sets the mode, the floor, and both thresholds, and
every save carries them forward; the stamp copies them onto its row
too, where it used to write only the columns it knew. Existing plans
keep `stamp_at_drawdown`, no floor, and the default thresholds, so
nothing changes until they are set. Migrations `0023_anchor_mode` and
`0024_bridge_guardrail` add the four `spend_plan` columns (issue #230).

v3.29.2 — Changing or pausing a fund plan no longer misprices the
months still due. The monthly catch-up is lazy and reads the fund's
plan each time it runs, so `PUT /api/funds/{id}` writing a new
`monthly_plan` before any read had funded the months already past
priced them at the new plan: a $500 plan two months behind, revised to
$1,000, received two $1,000 contributions on the next read. A pause
dropped them outright, since a fund without a plan is skipped, and
since v3.29.1 a later resume forgave them for good. The endpoint now
runs the catch-up before it writes a changed plan, the way it already
did for a changed target: the contributions due land at the plan in
force on their 1st, and the new plan, or the pause, applies from the
next 1st. A save that changes both the target and the plan settles
once, before either is written. Resuming a paused plan has nothing to
settle and is unchanged, as is re-saving the same plan. Reach was
narrow: only a `PUT` with no read before it, which the Funds & goals
screen never sends, since it reads `GET /api/funds` first. Months
already mispriced or dropped are untouched. No schema or migration
changes (issue #227).

v3.29.1 — Resuming a paused fund plan no longer backfills the paused
months. A fund without a monthly plan is skipped by the catch-up, so
its schedule's anchor stood still for as long as it was paused; setting
a plan again made every 1st since that anchor due, and the next read
appended one contribution per paused month, dated into those months. A
fund holding $4,200 and paused for three months jumped to $5,100 the
moment a $300 plan was set, and the closed months' `funds_in` and
safe-to-spend changed after the fact. `PUT /api/funds/{id}` now
re-anchors the schedule when a plan is set on a paused fund, with the
same zero-contribution, null-source `fund_entry` a raised or cleared
target appends: it restates today's balance, moves nothing, and funding
resumes on the next 1st. Paused months are forgiven, the way months
spent at target already were. A plan set on a 1st starts the month
after, and a save that resumes the plan and moves the target away
appends the one entry. Revising a plan that is already funding, or
re-saving a paused one, appends nothing. Contributions already
backfilled by an earlier resume are untouched. No schema or migration
changes (issue #223).

v3.29.0 — Safe-to-spend says what is still free once the envelopes
take their plans. The headline answers "what has not been spent yet",
which early in the month still includes money the envelopes are going
to claim, so it could not answer the question a one-off purchase
raises: can this happen this month, or should it wait?
`GET /api/budget-month` gains two derived fields. `envelopes_reserved`
is what the envelopes with room left are still expected to take — each
one's `planned − spent`, floored at zero — and `free_after_envelopes`
is `safe_to_spend` minus it. An overspent envelope reserves nothing
further, since its overspend is already in `total_spent`, and never
offsets another envelope's unspent room: with $300.00 of room in one
envelope and another $50.00 over, $300.00 is reserved, not $250.00. On
the current month the hero carries the pair under its formula pill —
"$1,700.00 free after envelopes · $300.00 still reserved" — and the
line is absent while paged, since a past month has nothing left to
reserve. `safe_to_spend` itself is unchanged: still the ledger truth
and the closing value the leftover line carries into the next month.
The envelopes card's "projected" subtotal now counts each envelope at
the larger of its plan or its spend instead of at its plan, so an
overspent envelope no longer understates it and "spent so far" plus
"still reserved" is the projection. The figure is conservative — it
assumes every envelope with room left is spent in full and that the
month's funding is complete. No schema or migration changes (issue
#202).

v3.28.1 — Archiving a fund returns its leftover balance to
safe-to-spend. The docs promised that an archived fund's balance "reads
as spendable again", but the zeroing entry an archive wrote carried no
source and no contribution, and the headline only counts
`monthly_plan` and `top_up` entries — so a goal archived with $10 left
dropped the $10 out of the fund and out of every total, the month-end
leftover included. The zeroing entry is now a release like any other: a
`top_up` whose contribution is the whole balance, negated. The archive
month's `fund_contributions` falls and its `safe_to_spend` rises by
what was still parked, and the release shows in the activity feed and
the budget report's funds flow. The fund log still reads the entry as
"Archived", and now says the same of a full release made by hand just
before archiving. The whole balance comes back whatever funded it, so a
hand-entered balance that never trimmed safe-to-spend should be
corrected to $0 before archiving if it should not be credited. Archives
made before this version are untouched. No schema or migration changes
(issue #201).

v3.28.0 — A fund or goal's target can be edited after it is created.
Targets change over time, but a target could only be set at creation:
the Edit form offered name, emoji and $ / month, and
`PUT /api/funds/{id}` silently dropped a `target_amount` — it returned
200 and changed nothing, so an API caller had no sign the edit failed.
The endpoint now takes `target_amount`, positive as on create and
stored in cents; an omitted one keeps the stored target and an explicit
null makes the fund open-ended. The Edit form on Funds & goals gains a
Target $ input prefilled with the current target — blank saves as
open-ended, as on the new-fund form — and the refetch after Save moves
the progress bar, the `saved / target` amount and the note at once. A
target lowered below the balance reads fully funded and releases
nothing. A target that moves away — raised, or cleared — never funds
the months already past: the monthly-plan catch-up reads the target
each time it runs, so every month the fund sat at the old target would
have been charged a contribution after the fact. The revision applies
what was still due under the old target, then restates today's balance
as the schedule's anchor, so funding resumes on the next 1st; the
restatement moves nothing, so the fund log and safe-to-spend never show
it. No schema or migration changes (issue #197).

v3.27.0 — The header shows the investable portfolio beside net worth.
Net worth counts the house, so it never said how much money there is to
spend; the investable total answers that, and now it is on every
screen. From 768px up the header carries two stats side by side —
Investable, then a thin divider and a slightly muted Net worth — both
to the cent; a narrower screen keeps Net worth alone, exactly as it
looked, so the sticky header never grows a second row on a phone.
`GET /api/net-worth` gains `investable`, read from the same latest
`v_net_worth` row as `current` (`null` with no balances) and the same
figure Guardrails divides by, so the two always agree; it rides the
existing net-worth refresh, so a saved balance moves both stats. The
decorative "S" badge is gone from the header at every width. No schema
or migration changes (issue #196).

v3.26.0 — Every data table is zebra-striped: the Ledger's monthly
balance entries and the Budget report's Plan vs. actual and Funds flow
tables give every other body row a faint background, one shared theme
color, so a figure can be followed across a wide table without reading
it off the row above or below. Rows are striped by position, so blank
months in the Budget report never break the pattern; header rows are
not striped. In the Ledger the newest month keeps its highlight, the
Brokerage subtotal keeps its tint over striped and plain rows alike,
and the loading row sits outside the pattern, so the stripes hold
still as older months load in. Frontend-only: no API, schema, or
migration changes (issue #195).

v3.25.16 — The "Data model · append-only" card is gone from the bottom
of Settings & data. The card described implementation details rather
than anything to do or configure on the screen, and it added visual
noise; the behaviour is unchanged — the data model is still
append-only, and `schema.sql` still lives in `docs/design`.
Frontend-only: no API, schema, or migration changes (issue #194).

v3.25.15 — The "· age bands in today's dollars — gaps follow the
annual target" hint is gone from the Spend schedule card title in
Settings & data. The hint only added visual noise; the behaviour is
unchanged — the bands are still in today's dollars, and gaps still
follow the annual target. Frontend-only: no API, schema, or migration
changes (issue #193).

v3.25.14 — Two hints are gone from the Mortgage card in Settings &
data: "· payoff is solved from the ledger" (the card title) and
"· survives payoff" (Escrow). The hints only added visual noise; the
behaviour is unchanged — the payoff is still solved from the ledger,
and escrow still survives payoff. Frontend-only: no API, schema, or
migration changes (issue #192).

v3.25.13 — Four hints are gone from the Assumptions card's config lines
in Settings & data: "· refined from tracking" (ETH growth), "· on the
staked balance" (Staking yield), "· at retirement" (Initial rate), and
"· stamps the anchor from actuals" (Drawdown start). The hints only
added visual noise; the behaviour is unchanged — the labels, values,
and the calculations behind them stay the same. Frontend-only: no API,
schema, or migration changes (issue #191).

v3.25.12 — The "· editable, dated" hint is gone from the Social
Security card title in Settings & data. The hint only added visual
noise; the behaviour is unchanged — the estimates are still editable
and dated. Frontend-only: no API, schema, or migration changes
(issue #190).

v3.25.11 — The "· shown beside the Ledger's balance form" hint is gone
from the Quick links card title in Settings & data. The hint only added
visual noise; the behaviour is unchanged — the links are still shown
beside the Ledger's balance form. Frontend-only: no API, schema, or
migration changes (issue #189).

v3.25.10 — The "· planned $ / month, effective-dated" hint is gone from
the Envelopes card title in Settings & data. The hint only added visual
noise; the behaviour is unchanged — envelope plans are still planned
dollars per month and still effective-dated. Frontend-only: no API,
schema, or migration changes (issue #188).

v3.25.9 — The "· stored positive, shown negative" hint is gone from the
Liabilities card title in Settings & data. The hint only added visual
noise; the behaviour is unchanged — liabilities are still stored
positive and shown negative. With no caller left, the accounts card's
hint prop is removed. Frontend-only: no API, schema, or migration
changes (issue #187).

v3.25.8 — The "· latest ledger value; later values go through the
Ledger" hint is gone from the Assets card title in Settings & data. The
hint only added visual noise; the behaviour is unchanged — the card
still shows each account's latest ledger value, and later values still
go through the Ledger. Frontend-only: no API, schema, or migration
changes (issue #186).

v3.25.7 — The "notes auto-calculate from target, saved & date" hint is
gone from the header of the Funds & goals card. The hint only added
visual noise; the behaviour is unchanged — fund notes still
auto-calculate from target, saved, and date. Frontend-only: no API,
schema, or migration changes (issue #185).

v3.25.6 — The "· money parked into and drawn from funds" suffix is gone
from the Funds flow title on the Budget report. The text only added
visual noise; the behaviour is unchanged — the table still shows each
month's fund contributions, draws, and net. Frontend-only: no API,
schema, or migration changes (issue #184).

v3.25.5 — The "· blank months have no data" suffix is gone from the
Plan vs. actual title on the Budget report. The text only added visual
noise; the behaviour is unchanged — months with no data still render
blank. Frontend-only: no API, schema, or migration changes (issue #183).

v3.25.4 — The envelopes card on Safe-to-spend draws a single rule
above its subtotals row. The subtotals row was added after the envelope
rows, so the last envelope kept its own bottom rule and two hairlines
stacked 8px apart; the rows now sit in their own container and the
subtotals' rule is the only divider. Frontend-only: no API, schema, or
migration changes (issue #203).

v3.25.3 — The "Each opens in a new tab · managed in Settings & data."
note is gone from the Quick links card on Ledger entries. The note only
added visual noise; the behaviour is unchanged — each link still opens
in a new tab and the links are still managed in Settings & data.
Frontend-only: no API, schema, or migration changes (issue #182).

v3.25.2 — The "Latest entry in a month wins · earlier rows kept as
history." note is gone from the Update this month's balances form on
Ledger entries. The note only added visual noise; the behaviour is
unchanged — the latest entry in a month still wins and earlier rows
are still kept as history. Frontend-only: no API, schema, or migration
changes (issue #181).

v3.25.1 — The "· one row per month" suffix is gone from the Monthly
balance entries title on Ledger entries. The table's layout already
makes that clear, so the text only added visual noise; the card header
now carries just the title. Frontend-only: no API, schema, or migration
changes (issue #180).

v3.25.0 — The envelopes card on Safe-to-spend lists the envelope
changed most recently first. The card followed the settings order all
month, so the envelope that was just changed could sit anywhere in the
list; now adding, editing, or deleting an expense moves its envelope
to the top, which keeps the envelopes in active use together and
confirms where the change landed. The order follows when the change
was made, not the transaction date, so a backdated expense jumps like
any other; envelopes untouched in the month follow in their settings
order, and a month with no changes yet reads exactly as before. A
delete counts even when it empties the envelope, any saved edit counts
even if only the note changed, and an expense moved between envelopes
or months marks both, the destination on top. Only discretionary
lines count, matching what the bars count as spent — a fund-funded
expense moves nothing, and neither does renaming an envelope or
changing its plan. `expense_line` could not supply the order — an
edit leaves no timestamp and a delete leaves no row — so migration
0022 adds `category_modification`, one row per envelope and budget
month written by `POST`, `PUT`, and `DELETE /api/expenses`, backfilled
from each envelope's newest discretionary expense. `GET
/api/budget-month` reports it as `modified_seq` on each envelope, a
counter rather than a timestamp so that two changes inside one second
still rank. Only the card reorders: the API's `categories` list and
the spending and edit forms keep the settings order (issue #179).

v3.24.0 — The leftover line on Safe-to-spend goes away once last
month's money is fully assigned. The line exists to prompt giving the
remainder a job, but after the last dollar was assigned it stayed on
the hero for the rest of the month — "May left $1,000.00 · $1,000.00
assigned · $0.00 unassigned" — with nothing left to act on; the
rollover entries in the fund log already record the assignment. It now
hides when unassigned reaches $0.00, judged to the cent so that
floating-point noise in the dollar sums cannot keep it alive (a
leftover of $0.30 assigned as $0.10 + $0.20 used to read
"over-assigned $0.00"). An over-assignment of a cent or more still
shows: that money came out of the current month's checking buffer.
Frontend-only: no API, schema, or migration changes (issue #178).

v3.23.0 — The envelopes card on Safe-to-spend now totals the month.
Each bar showed one category's progress, but nothing said how the
envelope plan as a whole was tracking. A footer under the bars reads
"$997.00 spent so far · $1,100.00 projected": the first sums what the
envelopes have spent, the second sums their plans. The projection is
deliberately fixed — an overspent envelope still counts at its plan,
so the figure is the month's envelope budget, not a forecast that
creeps up with overspending. Both are envelope-only and separate from
the headline, which depends on how much income funded the month.
Frontend-only: no API, schema, or migration changes (issue #177).

v3.22.3 — The "over is OK — trims safe-to-spend" hint is gone from
the envelopes card on Safe-to-spend. It added visual noise to the
screen and was no longer wanted; the card header now carries just the
month's title. Frontend-only: no API, schema, or migration changes
(issue #176).

v3.22.2 — The leftover line is back on Safe-to-spend. Funding a goal
"From last month's leftover" moved the money, but nothing showed the
leftover shrinking: the rollover entry is dated the day of the top-up,
so it lands in the new month's `rollover_assigned`, and the paged-back
hero — which v3.1.0 named as the line's replacement — never sees a
next-month-dated entry. After that release nothing in the frontend
read the field at all. The current month's hero now carries the line
under the formula pill — "October left $500.00 · $110.00 assigned ·
$390.00 unassigned" — from a second read of the previous month,
ticking down as the remainder is given a job, saying "over-assigned
$X" rather than hiding when more was assigned than the month left,
and absent while paged or when last month left nothing with nothing
assigned. Frontend-only: no API, schema, or migration changes
(issue #174).

v3.22.1 — A backdated fund draw lowers the balance. A fund keeps its
history as balance snapshots and shows the newest one, but a draw
took the latest balance and saved it on the row's own date. Once a
later entry existed — a receipt logged on the 3rd, after the 1st's
monthly contribution — the draw sat behind it and never showed: a
$300 expense left a $1,100 fund at $1,100, and the fund log read the
draw as −$200 and the $100 contribution as +$300. A fund draw now
takes the balance as of its own date, and every later entry shifts by
the amount in the same transaction, so the draw lowers the current
balance and each entry keeps its own delta. Edit and delete
corrections go through the same path, so a future-dated top-up no
longer hides them. The overdraw guard checks the lowest balance from
the draw's date onward. The backend container also runs on Pacific
time now (`TZ` in `compose.yaml`): on UTC, "today" turned over at
5 PM, which added next month's contributions on the evening of the
month's last day and set up this exact bug (issue #172).

v3.22.0 — Funds & Goals has a fund log. A fund drawn on a schedule —
🛟 1st Year Fund pays out a set amount each month — gave no way to
answer "did I already draw this month?" short of backtracking through
the Safe-to-spend feed, which can't filter to fund draws. The history
existed as `fund_entry` snapshots, but nothing read them back, and a
`spend` entry never said which row drew it. Migration 0021 adds
`expense_id` and `income_id` to `fund_entry` (`ON DELETE SET NULL`),
and every `spend` entry the server writes now carries its link: the
draw, an edit's delta, a moved row's reversal and fresh draw, and a
delete's reversal, whose link clears with the row.
`GET /api/fund-entries` reads a calendar month of the log, newest
first, each entry with its signed delta from the fund's previous
snapshot, its balance after, and the linked row's current label and
kind (draw, edit, reversal); entries that move nothing are skipped,
and monthly contributions appear only when filtered to one fund.
`PUT /api/fund-entries/{id}/link` backfills an older entry's link
without touching a balance. On screen, the log takes the third column
beside the funds (stacking below them under `lg`), pages a month at a
time, and reads each line as the row behind it — "The Home Depot",
"· edited", "· reversed" — or as Withdrawn, Returned, Monthly
contribution, Top-up, Rollover, Correction, or Archived. Clicking a
fund card filters the log through `?fund=`, with a "Filtering" chip to
clear it, and each fund row on Safe-to-spend links straight there.
Entries written before this release read "Withdrawn" until the
post-deploy backfill links them (issue #169).

v3.21.0 — Safe-to-spend's add-forms float below three columns. The
view earns its third column only past 1560px, so at every common laptop
width the two add-forms fell into the second row under the tall
envelopes-and-funds stack, and on a phone they came last, under the
whole activity feed — logging an expense meant scrolling to the bottom
first. Below the `3col` breakpoint the forms now leave the grid: a
floating + button in the bottom-right corner opens a menu of Add
spending and Add income, and the pick opens that form in a panel docked
bottom-right from 768px up, or a full-width bottom sheet below it. The
panel is non-modal — no backdrop, so the new entry can be watched
landing in Activity — and a successful add, Esc, or ✕ closes it,
discarding a half-filled form so reopening starts blank. The past-month
"Posts to" hint rides inside the form as before. On a phone the sheet
follows `visualViewport`, lifting above the on-screen keyboard, since
iOS Safari otherwise leaves a fixed sheet behind it. At 1560px and up
nothing changes (issue #168).

v3.20.0 — State income tax is modelled. `tax_param.state_treatment`
has said `CA_ordinary` since the first schema and nothing read it:
the engines were federal-only, so a California plan reported zero
tax in exactly the low-income years the 0% federal bracket makes
attractive — the years state tax is the whole bill. Migration 0020
adds `state_brackets`, `state_std_deduction`, and a flat
`state_exemption_credit` beside the federal columns, and the
sourcing waterfall now grosses every draw up for the federal leg and
the state leg together — one marginal walk over both tables at once,
each from its own position with its own deduction, the state's walk
counting realized gains as ordinary income and the credit taken off
the year's first state tax in order. Every step and the staking
charge report their federal and state halves apart
(`federal_tax`/`state_tax`, `federal_ordinary_tax`/
`state_ordinary_tax`), the forecast inherits the schedule every
simulated year, and a `CA_ordinary` year with no state brackets is
flagged `state_tax_not_modelled` the way #161 flags the federal
table; `NONE` is a state with no income tax and needs no schedule.
`state_treatment` admits only those two spellings (422 otherwise).
The Withdrawals waterfall shows the split on each taxed step and
under the staking-tax row, the Settings tax card shows the state
schedule and flags a California year without one, and the tax form
gains a state-treatment select, the state fields, and an add-row
button under both bracket tables — a year with no schedule could
never get one through the form before. The seed carries the 2024
California MFJ schedule as a placeholder (issue #162).

v3.19.4 — A disabled tax effect says so. `tax_param.ordinary_brackets`
and `assumption.staking_yield_pct` are nullable on purpose, and the
engines read a null as a legitimate default — but a null bracket
table makes every 401(k) dollar and all staking income tax-free for
the rest of the simulation, and a null yield makes a staked position
earn nothing, each flattering the plan with no signal in the
response. `GET /api/sourcing` and `GET /api/forecast` now carry
`warnings`, naming each effect the config leaves out
(`ordinary_income_untaxed`, `staking_income_not_modelled`) — the
forecast reads them after its overrides, so a what-if yield clears
the staking one. The Withdrawals waterfall and the Forecast verdict
show the notes in amber, and the Settings tax card flags a year with
no ordinary brackets the way an empty spend schedule is flagged, so
an unconfigured plan can be told from a configured one (issue #161).

v3.19.3 — Staking income is spent after its tax. The sourcing
waterfall credited staking rewards against the year's gap at their
gross amount and passed the same figure as ordinary income, which
shrank the 0% LTCG headroom but was never itself taxed — only bucket
draws carried a tax line — so the plan spent the untaxed reward and
paid the headroom penalty, the wrong half of the trade. The engine
now charges the tax on its own ordinary income in the year it lands
(the standard deduction shelters it first, then the year's brackets)
and credits only the after-tax amount to the gap; a 401(k) draw still
stacks on top of it, so the walk stays consistent. `/api/sourcing`
reports the charge as `ordinary_tax`, the forecast and the
max-affordable solver inherit it every simulated year, and the
Withdrawals waterfall shows a `+ Tax on staking income` row whenever
there is some, so its lines keep adding up. At today's yields the
reward sits under the standard deduction and nothing changes; the
fix matters for the years the stack is large enough to owe (issue
#160).

v3.19.2 — A spend override moves a fully-banded plan. With a saved
spend-band schedule covering every simulated year, `?spend=` on
`GET /api/forecast` survived only as the baseline the band deltas
were measured against: every year simulated at its band amount, two
calls differing only in `spend` returned identical outcomes, and each
echoed the level it was asked for and never ran. A lone `?spend=` now
means what a sensitivity row already meant — "live at this overall
level" — and scales the saved schedule by spend over the plan's
`annual_target`, echoing the scaled `bands` so the response describes
the run it made. `GET /api/forecast/max-affordable` reads the
override the same way. Explicit `band=` amounts stay literal, with
`spend` the level outside them, so the Forecast screen's baseline
slider and dragged bands behave exactly as before (issue #159).

v3.19.1 — The 0% LTCG headroom keeps the unused standard deduction.
The sourcing waterfall measured its tax-free gain headroom as the
ceiling minus taxable ordinary income, which threw the standard
deduction away whenever ordinary income did not consume it — exactly
the early-retirement year the waterfall exists for. The 0% bracket is
a taxable-income threshold, so the unused deduction now extends the
headroom, the same shelter the 401(k) path already gave an ordinary
draw; `/api/sourcing`, the forecast, and the max-affordable solver
stop charging 15% on up to a standard deduction's worth of gain that
owes nothing. The one-pass simplification widens to match: a year
that sells past the headroom and then taps the 401(k) lets both claim
the same unused deduction. The seed's 2026 row and the test fixtures
move from the 2025 ceiling (96,700) to the statutory 2026 MFJ figures
— 98,900, and a 32,200 standard deduction in the seed (issue #158).

v3.19.0 — The budget report reads lifestyle spend, and fund activity
gets its own table. v3.18.0's consumption-basis actual was honest cash
accounting but the wrong instrument for "what does my lifestyle cost,
and is it on plan?": a goal purchase saved for over years booked
entirely in its delivery month, so a month lived exactly on plan could
read at several times target and wreck the variance and cumulative
columns. actual now sums only `funded_from='discretionary'` category
lines, still split by the mandatory flag — pre-funded spending was
already smoothed by the fund as it was saved, and the draw is parked
money materializing — which also retires the "uncategorized draw
counts as discretionary" rule.

Fund saving and fund spending stay on the screen, visible and netted,
in a Funds flow table below the report: In is the calendar month's
monthly-plan, top-up, and rollover contributions (a release reads
negative) — rollover's first appearance in the report — Out nets the
month's `'spend'`-source entries so compensating corrections from
edits and deletes cancel, and Net is their sum. On the budget-year
rows `funds_in`/`funds_out` replace `contributions`, so one response
feeds both tables. Safe-to-spend and the guardrails' trailing-spend
numerator keep their definitions (issue #156).

v3.18.0 — The budget report reads consumption, not cash flow, and
splits it into mandatory and discretionary. Until now the report's
actual used the Safe-to-spend definition — discretionary lines plus
every monthly-plan and top-up fund contribution — so a fund restored
after a draw, a windfall parked into a goal, or an extra savings top-up
all read as spending; in a real month more than half the reported actual
was transfers. actual now sums the month's expense lines by budget
month, fund-funded one-offs included, and the monthly-plan/top-up sum
rides apart in a new `contributions` field — a muted To funds column —
where parked money stays visible without inflating the spending story.
Safe-to-spend keeps its money-leaving-the-pool definition; only the
report changes.

Real spending further splits by a new settable category flag: migration
0019 renames the dormant `category.is_fixed` — designed for a fixed-bill
auto-fill that was never built, never settable through the API, and so 0
on every row — to `is_mandatory`: Groceries and Mortgage can't be cut,
everything else can. The flag rides on POST/PUT `/api/categories` and a
Mandatory checkbox on the Settings envelope row edit and add form, and
the report's `mandatory` and `discretionary` columns sum to actual, with
uncategorized lines — most fund-funded one-offs — counting
discretionary, since a line only lands on the mandatory side by saying
so (issue #154).

v3.17.0 — Income can draw from a fund, so funding a month out of a
sinking fund is one action. `POST /api/income` takes an optional
`drawn_from_fund_id` and appends the paired `'spend'` fund entry in the
same transaction — the mirror of a fund-funded expense — with the same
guards: an overdraw is a 422 that writes nothing, an unknown fund a 404.
Until now the second half was a hand-entered balance correction, and
skipping it failed silently: the month funded correctly while the fund
stayed overstated, its runway reading longer than it was. The `'spend'`
source keeps the entry out of the fund_contributions headline, the feed,
and the budget-year actual, so the income row stays the only mover of
safe-to-spend and nothing double-counts.

Edits and deletes reverse through the expense side's compensating-entry
rules: a same-fund amount change appends one delta entry dated today, a
cleared or moved draw reverses the old and draws the new, and the guard
re-applies before anything is written. Migration 0018 adds the nullable
`income_event.drawn_from_fund_id` column that tells them what to
reverse.

In the income forms — create and edit — a Draw-from select renders only
while the source is a transfer-in: paychecks, dividends, staking and
interest never come out of a fund, so the common case keeps its shape.
Switching the source away clears the pick, the edit form sends the pick
on every save (a form blind to it would silently reverse the draw on the
full-replace PUT), and income submits now refetch the funds card, which
steps down the moment a drawn income lands (issue #148).

v3.16.0 — Staking income is a yield on the staked balance. The year's
income is `staking_yield_pct` applied to the balance actually staked,
re-evaluated every simulated year, so it moves with the position: it
falls as the stack is drawn down and stops when the stack does. The
forecast engine takes the yield per simulated year and the sourcing
waterfall resolves it from the effective assumptions row, so both readers
follow one rule (issue #139).

The rate is config rather than source. `assumption.staking_yield_pct`
joins `return_pct`, `inflation_pct`, and `eth_growth_pct` on the same
effective-dated, append-only row — a figure describing the actual
portfolio belongs in the database this repository does not carry, and it
gets revised over decades with the history kept. Migration 0017 adds the
column, nullable. Null models no staking income at all, which is what
every existing database reads until a rate is entered: the same "don't
model it" contract `eth_growth_pct` already had, not a zero.

`?staking_yield_pct=` overrides it transiently on `GET /api/forecast` and
on the max-affordable solver, echoed back with the other resolved inputs
and never written, the way the Forecast screen's other rates already work.
Settings' Assumptions card sets and clears the rate beside ETH growth.
That last part is load-bearing rather than cosmetic: every save on that
card appends a whole new assumptions row, so a card blind to the yield
would have dropped it the first time anything else there was edited.

v3.15.0 — Balance entries record a cost basis, so a taxable bucket
stops reading as 100% gain. `balance_entry.cost_basis` has been in the
schema since the first migration and the sourcing loader has always read
it, but nothing outside the seed could write one: the POST dropped the
field, and there is no `tax_lot` endpoint. Both of the loader's basis
sources were therefore empty in the real database, every bucket resolved
to zero basis, and the waterfall priced every sale as pure gain — the
most pessimistic reading available. Every taxable draw was grossed up at
the full 15%, and the ETH bucket's tax-free proceeds sat at their floor
(issue #138).

The field now rides along on the balance entry, in dollars, and appears
on the form for the accounts whose gains are actually priced: Ethereum
and the three brokerage funds. A negative one is a 422 — it would put
the gain fraction above 1.0 and tax more gain than a sale can hold.

Basis also carries forward. The loader takes the balance from an
account's newest entry and the basis from its newest entry that recorded
one, which is rarely the same row: basis is settled once a year, when
the tax documents are, while balances are entered monthly. Reading both
off the newest row would have dropped the figure the month after it was
typed, silently — nothing on screen would say so, only the projection
would move. Null still means unknown rather than zero; the unknown is
now answered with the last thing known, the way a balance carries
forward until the next entry supersedes it. Between snapshots the basis
is stale against a grown balance, which overstates gain and overstates
tax — the conservative direction, and the right one for a forecast
rather than a return.

Recording real basis is worth roughly 8% of the age-100 balance for the
brokerage alone, and more with ETH's basis entered.

v3.14.1 — The three-column Safe-to-spend actually reaches three
columns. v3.14.0 gated the split on min-[1560px], an arbitrary Tailwind
variant — and Tailwind emits every arbitrary variant ahead of the
theme's named breakpoints. Past 1560px both media queries matched at
equal specificity, so md:grid-cols-2, sitting later in the stylesheet,
won every time: the rule existed, generated real CSS, and never once
applied. An ultra-wide screen got the two-column layout the release
claimed to replace.

1560px is a named breakpoint now, 3col, which Tailwind sorts by its
value into the cascade between 2xl and 3xl — after md, where it can win
the overlap. The arithmetic behind the number lives in the breakpoint's
own comment rather than the view's. Measured in the browser this time
and not in the compiled stylesheet alone: two columns at a 1559px
viewport, three at 1560px, 408px-wide columns at 1600px, and one
column with no horizontal scroll at an iPhone's 390px.

v3.14.0 — Safe-to-spend spreads across the screen it is given. The
view was two columns: the hero, envelopes and funds stacked in the
left, the two add-forms and the activity feed in the right. That put
three cards' worth of height against two, so the right column ran long
and the feed — the thing you check after entering a spend — fell below
the fold, while the headline number sat in a half-width card (issue
#145).

The hero now spans the full width under the month pager, and the cards
beneath it take a column each: envelopes and funds, the activity feed,
the two forms. The columns come out close in height and the feed is
visible without scrolling.

Three columns wait for the width to earn them rather than for a
breakpoint chosen by eye. The 248px sidebar and the shell's padding
take 320px of the viewport, and three 400px columns with their two
20px gaps need 1240px of what is left — so the split happens at
1560px, and every column above it is at least 400px wide. Below that
the view falls to two columns at 768px and one on a phone, where every
card stacks full width in the order it reads: pager, hero, envelopes,
funds, activity, spending, income. Frontend-only: no API change.

v3.13.0 — The forecast reports each year's January 1 balance. The
simulation ran grow → record → withdraw, so every plotted balance was
last year's close plus a full year of real return, taken before that
year's spending came out. That is not a date anyone can name, which
made the balance-by-bucket chart hard to reason about — and the first
bar was worst: not the money actually held, but today's balance with a
year of growth already applied (issue #137).

The snapshot now precedes the growth. With a January 1 birthdate an age
is exactly one calendar year, so age N is that year's January 1 and the
first row is the balances sitting in the ledger today — labeled
"Today", since it is the one column whose heading would otherwise claim
a date still to come. The simulation itself is untouched: growth and
the withdrawal still run in that order over the same numbers, so draws,
run-out age, and unaffordable years are identical to the digit. Only
the snapshot point moved.

`balance_at_100` falls by one year of growth as a result, because it is
now the age-100 opening balance — and that is the point. The headline
in the verdict hero is exactly the rightmost bar of the chart beneath
it, where the two used to disagree by a year of compounding.

v3.12.0 — ETH empties before the brokerage is touched. `_draw_ltcg`
stopped the ETH step the moment the 0% LTCG headroom was spent, so the
annual ETH draw was capped at whatever that ceiling bought. Once the
spend schedule steps up mid-plan the cap covers only about three
quarters of the year's gap; the remainder fell to the taxable
brokerage, whose grossed-up draw slightly exceeds its real growth. The
forecast therefore showed the brokerage bleeding down from the mid-40s
while the large majority of the ETH position sat untouched — a chart
modelling a policy we do not intend to follow (issue #136).

One flag was doing two unrelated jobs. `Bucket.headroom_only` capped
the draw *and* identified the ETH bucket for the forecast's growth-rate
override and the staking-income rule, so simply clearing it would have
silently dropped both. It is now `Bucket.is_eth`, identity only, and
the taxed leg runs for every LTCG bucket: ETH stays priority 1 and
drains fully, tax-free inside the headroom and then at 15% on the gain
portion. ETH exhausts about six years earlier, the brokerage peaks some
48% higher a decade later and stops declining, and the age-100 balance
costs about 2.8% — the price of selling low-basis ETH above the
headroom, nearly all of it won back by leaving the brokerage
compounding. The plan still does not run out.

The README stops being four documents in a trench coat. The 520-line
API reference, the 400-line screen tour, and the 869-line changelog
moved verbatim to `docs/api.md`, `docs/screens.md`, and `CHANGELOG.md`
— this file. What remains is 221 lines: what Sereno is, how to run it,
how to check it, and where the rest lives.

v3.11.0 — The access gate actually fires. The `access_age` check sat
behind an `elif` on tax treatment, so it was unreachable for any bucket
that was not `ORDINARY` (issue #135) — and `load_buckets` collapsed
every non-ordinary tag into `LTCG`, which the engine had no third
member to express. The real 401(k) and HSA accounts, tagged `TAX_FREE`,
therefore drew freely at *any* age and paid 15% capital-gains tax on
money that owes none: at 40, against a stored gate of 62, the waterfall
handed over $573,954 and took $86,093 in tax that does not exist. The
gate now runs before the treatment branch, for every bucket, and a
locked draw leaves the 0% headroom intact for the buckets behind it
instead of spending it. `TAX_FREE` joins `BucketTreatment` with a draw
that realizes no gain and stacks on no ordinary income.

One bucket per `withdrawal_priority` could not hold the accounts it was
being asked to: a tier took its treatment from whichever row SQLite
returned last and its gate from the first, so a 401(k) at 59½ sharing
priority 3 with an HSA at 65 unlocked the HSA five and a half years
early. Accounts now group by everything that decides their answer —
tier, treatment, gate age, and, where there is a gate, their owner —
with the owner deliberately dropped from the key for ungated accounts
so ETH and brokerage never fragment on a field that cannot change their
result. A tier that splits keeps its plain label where it doesn't and
names only the differing part where it does: `401(k) · you`,
`401(k) · spouse`. HSAs become the fourth tier, tax-free and drawn last.

Two people of different ages needed two gates. `account.owner` has been
a column since the first migration with nothing to write it; it is now
part of the classification body and an Owner select in Settings, beside
a fourth withdrawal priority. A second sanitized constant stands in for
the spouse's birthdate and `age_offsets` derives the whole-year gap from
the pair rather than writing it down — neither is a real birthday, and
no birthdate lives in the schema. Each bucket carries its owner's offset
from the simulation's axis, so `?age=` and `start_age` stay *your* age
while her gates land on hers: at your 66 the 401(k) is open and her HSA
is not, because she is 63.

The screens stop guessing. `59.5` was hardcoded in the bridge card's
heading and year count, in the chart legend, in `bridgeCopy`'s search
window and its literal "31+ yrs", and in the 401(k) rule card — all
disagreeing with accounts that said 62. Every one of them now reads the
data: steps report their bucket's `access_age`, the forecast reports
`first_unlock_age`, the bridge card names that age and disappears when
nothing is gated, and the rule cards drop the lock sentence for a tier
with no gate. The chart gains an HSA band, and its series sums by tier
rather than by bucket name — a tier split between two owners used to
match neither band and read as zero.

v3.10.0 — The Ledger says which way the money went. The table showed
absolute balances only, so telling whether an account grew or shrank —
and by how much — meant reading two rows and subtracting by hand, and
the three brokerage funds, held as one position, had to be added up by
eye across three columns (issue #132). Every figure now carries its
change from the previous month inside the same cell — no new columns,
which would have taken the table from 17 to roughly 32 — smaller and
lighter than the balance it annotates, green favorable and red
unfavorable. The subtraction happens on the already-signed display
value, so one rule covers an asset that grew and a debt that shrank: a
mortgage paid down reads as a green rise beside a balance that keeps
its liability red, since that red means "this is a liability", not
"this got worse". No-change and no-data stay visually apart — a muted
$0.00 where a balance carried forward untouched, a faint em dash where
there is no prior entry, so an account's first month is never a
full-value gain. A derived Brokerage subtotal joins the columns after
the last fund, summing by `kind = 'brokerage_fund'` rather than by the
three fund names; the table's columns became a discriminated union so a
derived column cannot be mistaken for an account, and net worth is
untouched — it is summed server-side from real account rows.
Frontend-only: no API change.

v3.9.0 — The layout uses ultra-wide displays. Every route was capped
at 1180px and the responsive ladder stopped at `lg:`, so a 3440px
monitor rendered the same layout as a 1024px laptop and left ~2,000px
of empty page while the Ledger's table scrolled horizontally inside
~714px (issue #131). The shell now widens where the viewport can
supply the width — 1500px at `xl`, 1800px at `2xl`, 2200px at a new
`3xl` breakpoint (120rem) in the theme — while the design handoff's
1180px baseline stays exactly as specified below ~1500px viewports.
Two views ride the new room: the Ledger re-splits at `2xl` to pin the
balance-form column at its designed 440px so the table absorbs every
further pixel (no horizontal scroll at typical account counts), and
the Forecast sheds its own 1000px cap above `xl` so the year-bar
chart gets ~33px per year instead of ~15px. Prose- and form-heavy
views (Settings, Funds, Guardrails, Mortgage, Withdrawals) keep their
designed measure on purpose — stretching a form to 2200px hurts
readability. Frontend-only: no API change.

v3.8.0 — The Ledger stops growing without a ceiling. Nothing in the
ledger path was bounded: `GET /api/ledger` selected every row of
`v_account_monthly` with no limit, no cursor and no date floor,
`ledgerRows` mapped every month it received, and `LedgerTable` rendered
every one of them — one row per month, forever. Twenty rows today, a
hundred and twenty in ten years, and the view underneath grows faster
than the DOM does, since it joins every distinct month against every
balance entry before ranking. The endpoint now serves one page: the
twelve newest months by default, older ones behind a `before=YYYY-MM`
cursor, sized by a bounded `limit` (an unbounded one, or a "show all",
would just re-open the query the paging closes) and carrying `has_more`
so the caller knows when to stop. A page is measured in whole months and
never rows — one month is one row per account — and its month list comes
from `balance_entry` rather than the view, so both reads are bounded to
the page's range. The table opens on those twelve and appends the next
page when a sentinel row below the last month scrolls into view: an
`IntersectionObserver` against the viewport, so an iOS momentum flick
pages the same as a wheel, with one request in flight at a time, a
loading row while it is out, and the row gone once the oldest month is on
screen. Balance prefills are untouched — the monthly view carries
balances forward, so every active account is already in the newest month,
and a partial list of months was never a partial list of accounts. What
this does not fix is the view's own shape: paging bounds the payload and
the DOM, not the month x entry join, which stays quadratic in history.
Minor: the ledger response is an object rather than a bare list now, and
its callers ship with it.

v3.7.0 — The deploy checkout's `git status` is clean. A reverse-proxied
deployment needed two settings this repo deliberately doesn't carry — a
compose override joining the frontend to the proxy's network, and the
public hostname in `vite.config.ts`'s `allowedHosts` and HMR config — so
the deploy box always showed an untracked file and a modified tracked
one. That noise hid real drift, and it made `git reset --hard`, the
natural reflex when a pull complains about local changes, a site-down
event twice over: a 502 once the frontend left the proxy network, then a
403 from Vite's host check once the 502 was fixed (2026-08-26). The
hostname now arrives through the `SERENO_PUBLIC_HOST` env var, read by a
tested pure helper that adds `allowedHosts` and a `wss`:443 HMR host
when set and nothing at all when unset — local dev and CI byte-identical
to before — and `compose.override.yaml`, the conventional Compose name
for local-only overrides, is gitignored. Only ignored files differ on
the deploy box now, and the README's new deployment section documents
both halves. Minor: an additive configuration interface, nothing changed
when unset.

v3.6.0 — Guardrails measured intent, not behaviour: the withdrawal
rate was computed from the spend plan's annual target, so spending
could drift arbitrarily far from plan without the zone moving, literal
portfolio withdrawals would have read 0% while a pre-funded cash
buffer was consumed and then spiked when it emptied, and the
at-retirement anchor rate was a hand-set constant nothing ever
captured from reality. The default numerator is now the trailing
twelve complete months of actual spending — discretionary lines plus
fund outflows, never fund contributions, funding source deliberately
ignored so the measure stays continuous across the buffer-to-portfolio
transition — with the target standing in until a year of history
exists, labeled by `spend_source` and `spend_months` so a short window
is never dressed up as a year. The spend plan gains an effective-dated
`drawdown_start` (migration 0016, set from the Settings Assumptions
card): before it the Guardrails screen and Dashboard card mark the
zone as a readiness check rather than a live trigger, and the first
read on or after it stamps a new plan row whose `initial_rate` is the
actual rate as of that date — once, deterministically, with a later
hand revision always winning. The engine is untouched — this is the
API layer choosing a better numerator — the denominator's cash
exclusion is now documented as a decision rather than an artifact of
account flags, and the raise/cut triggers drift with actual spending
by design. Independent of the age-banded spend schedule (#118), which
plans hypothetical future years; a band schedule never feeds the
guardrail rate.

v3.5.0 — The longevity forecast assumed one flat spend level from the
current age to 100, and real spending is not flat: it steps up through
peak years, down as activity declines, ends when a mortgage is paid
off, and rises again for late-life care — modelled flat, a
mediocre-return forecast can report running out decades early purely
because it never stops charging for expenses with a known end date.
Spending is now an age-banded schedule: effective-dated, append-only
rows of "from year, to year, annual amount" in today's dollars, a gap
meaning "no change from baseline" so one band needs no lifetime
schedule around it, and overlaps rejected naming the two rows. The
engine did not change — a schedule compiles in the API layer to the
zero-amount ongoing deltas the purchase machinery already understands
— and the schedule is editable where the question gets asked: on the
Forecast screen as rows or a draggable step-chart sharing the balance
chart's x-axis, transient until Save to plan writes a new version, and
under Settings as the Spend schedule card. The saved schedule is every
bare caller's default, the max-affordable solver prices purchases
against it, and sensitivity levels scale the whole schedule. Guardrails
deliberately stay on the flat target (#119): they monitor history,
while this schedule plans hypothetical future years.

v3.4.0 — The mortgage is the largest line in the budget and the only
one with a known end date, but nothing in Sereno knew it was a loan. It
sat in the ledger as a balance and in the budget as one undifferentiated
monthly amount, which lost three facts: when the payment stops, that
escrow outlives payoff while principal & interest does not, and that a
payment fixed in nominal terms costs less in real terms every year —
the forecast runs in today's dollars, so a flat real amount
over-inflates the payment beforehand and never ends it afterward.
Mortgage terms are now effective-dated config like assumptions and the
spend plan — rate, P&I, extra principal, escrow, linked to the liability
account — and everything else is derived rather than stored. The payoff
date in particular: any maturity date typed by hand goes stale the
moment the extra payment changes, so it is solved each time from the
balance the ledger already tracks. A new Plan screen reads out the
payoff month and the age then, the term and interest left, what the
extra principal buys against the P&I-only schedule ("saves 32 months and
$6,840.04 of interest"), and the payment today beside its real value at
payoff. Escrow is stored apart and shown apart, because it is the part
that keeps running.

v3.3.0 — The forecast chart's tooltip answers "what is my net worth
that year?". It listed four dollar lines — ETH, brokerage, 401(k),
Social Security — of which only the first three are summable: the
fourth is an annual income flow, and nothing but a `/yr` suffix said
so, which made the obvious reading of the tooltip (add the lines up)
the wrong one. The tooltip now leads with a bold portfolio total —
the three balances, Social Security deliberately excluded — carrying
the change against the previous simulated year beside it
("$1,600,000.00 (+$45,000.00)"), and Social Security sits below a
rule so the stock/flow split is visual rather than implied. The sum
is derived once per column in `chartColumns`, alongside every other
figure the chart already precomputes, so the render path stays free
of arithmetic and the exclusion rule has one testable home.

v3.2.1 — The containers come back after a reboot. Neither service declared a
restart policy, so Docker defaulted both to `no`: a host reboot left the
backend and frontend sitting in `Exited` while every other service on the
same machine (which do declare one) came up with the daemon, and the site
stayed down until someone noticed and ran `docker compose up -d` by hand.
Both services now declare `restart: unless-stopped` — restarted after a crash
or a reboot, but left alone once stopped deliberately, so `docker compose
down` and `Ctrl-C` still mean what they always did. Compose applies restart
policies to `up` containers only, so the one-off `docker compose run --rm`
check commands are unaffected: a failing lint or test run still exits once
with its status instead of looping.

v3.2.0 — Every dollar amount shows exact cents. formatUsd, the
app-wide money formatter, rounded to whole dollars before formatting,
so cents were discarded on all 20 modules it reaches — while the
dashboard's activity feed kept a private conditional-cents formatter,
so the same screen disagreed with itself: "−$28.40" in the feed
beside a funds card showing "$500" (issue #113). Every surface now
formats two fixed decimals through the one shared formatUsd, negative
sign placement kept ("-$1,234.56"), which also stops display rounding
from concealing real data: the guardrail trigger portfolios and the
sourcing waterfall's taxed draws carry true fractional cents
("$103,092.78" rendered as "$103,093"), and a fund's displayed
balance now matches its stored balance to the cent — the visibility
half of #112's drift. The balance form's seeds follow suit: money
prefills with exact cents, and the ETH quantity seeds through a new
five-decimal formatter — the old locale default rounded quantities at
the third decimal, so a fractional holding re-saved from its own
prefill would silently change. Abbreviated forecast figures ("$1.25M")
and percentages keep their precision; cents are meaningless at that
scale. Frontend-only: the API has served exact-cent dollars since
v3.1.1.

v3.1.1 — Ledger money is stored as integer cents, and the fund guards
stop throwing false 422s. Every money value was a Python float over
NUMERIC storage, and the append-only ledgers recompute each row as
previous + delta, so representation error accumulated down the chain: a
fund topped up 14.82 + 68.57 + 90.89 and spent 74.95 stored
99.32999999999997 under a displayed $99.33, and the overdraw guards
compared that raw float against the entered amount — releasing the
displayed balance, or spending the fund down to zero, was rejected, so
a fund could never be emptied from the UI (issue #112). Migration 0013
converts the eight ledger-money columns (fund balances and
contributions, expense and income amounts, account balances, envelope
plans, fund targets and monthly plans) to INTEGER cents, healing the
drift already stored with ROUND(value × 100), and the API converts at
the boundary — JSON stays dollars, so the frontend is untouched. All
balance arithmetic and guard comparisons now run in integer cents,
which makes the drift structurally impossible rather than rounded away
after the fact. Rates, ETH quantity and price, cost basis, and the
config tables keep fractional precision — they are projection inputs,
not ledger money — and an ETH entry's quantity × price now rounds to
exact cents at write. Deploying runs the migration at startup; back up
the database file first.

v3.1.0 — The Safe-to-spend view pages whole months. The Activity card's
back/forward buttons paged only the feed — the hero and envelopes
stayed pinned to the current month, so there was no way to see how the
envelopes stood in a past month, and the 1st-of-the-month leftover
question lived in a small footnote line below the income form. A month
pager above the hero now steps the entire view one month at a time,
uncapped in both directions, through the existing
`GET /api/budget-month?month=` param — hero, envelopes, forms, and a
single-month Activity card all following the viewed month (the
Dashboard's feed keeps its own paging untouched) — and the leftover
line retires: last month's closing Safe-to-spend is the paged-back
month's own hero, so the label was redundant. Both add-forms post to
the month on screen: the spending form always sends an explicit
`budget_month` and wears a "Posts to May 2026" line while the view
stands off the month it opened to, and the income form's funds-month
window derives from the viewed month instead of today — so a row
entered while looking at May lands in May, not silently in the real
current month. Frontend-only: the API already served any month.

v3.0.0 — The reported version stops lying. `GET /api/health` returned
`sereno.__version__`, a hardcoded string last bumped at 2.7.0 while
`pyproject.toml` moved on — every deploy since introduced itself as
2.7.0, which sent a production investigation down a false "the
deployment is lagging" path (discovered while diagnosing v2.14.1's
duplicate-funding bug). `__version__` now derives from the installed
package's metadata via `importlib.metadata`, built from
`pyproject.toml` at image build time, so the endpoint reports what is
actually deployed and a bump can never be forgotten; `uv.lock`'s own
stale `sereno 2.7.0` entry is refreshed to match. The sidebar shows
the deployed version in small muted text under the month label,
fetched once from `/api/health`, so checking what's running no longer
means curling the API. One dev-mode caveat: compose mounts only `src/`
and `tests/`, so the dev server reports the version baked at the last
`docker compose build` — a real deploy rebuilds the image, which is
the point.

v2.14.1 — Racing first-of-month reads stop double-funding the month.
The monthly-plan catch-up runs on every funds and budget read, and the
dashboard fires `GET /api/budget-month` and `GET /api/funds` in
parallel on mount; on the first load of a new month, each request's
own connection could read the funds' anchors before either committed,
so both concluded the month was due and each inserted a full set of
`monthly_plan` entries — every funding line twice in the feed, the
month's contributions total doubled, every fund's balance one
contribution high (observed in production on 2026-08-01). Migration
0012 adds a partial unique index — one `monthly_plan` entry per fund
per date; NULL, `top_up`, and `spend` same-date duplicates stay legal,
since restating a balance twice or spending from a fund twice in a day
is real usage — and the catch-up's insert becomes `INSERT OR IGNORE`,
so a losing racer is a silent no-op under any interleaving. Deploying
0012 onto a database still holding duplicated rows fails loudly at
startup by design: the unique index cannot build over them, so the
data cleanup (tracked separately) must land first.

v2.14.0 — Fund moves land in the month they belong to. Top-ups were
always stamped `date.today()`, so funding a coming budget month from a
fund double-counted spendable money — the release raised the current
month's headline while the transfer income raised the target month's —
and a park recorded late charged the wrong month; the headline-neutral
restatement existed only as curl against `POST /api/fund-entries`.
`POST /api/funds/{id}/top-up` gains an optional `as_of_date` (default
today): the entry scopes into its calendar month — the headline, feed,
and yearly actual already group by `substr(as_of_date, 1, 7)` — a date
behind the fund's latest entry is a 422 (snapshots resolve
newest-first, so a mid-chain insert would silently drop out of the
balance), and due monthly plans are applied through the date before
the entry lands, so a move dated on a 1st can never swallow that
month's planned contribution. The top-up form gains the matching
"As of" date, and each fund row gains Correct balance — an inline form
posting a hand-entered entry dated today, the NULL-source restatement
safe-to-spend deliberately ignores — so reconciling a fund against the
real account and the income-row + fund-drawdown month-funding recipe
both work from a phone. No migration: `fund_entry` already carries
every column.

v2.13.0 — Envelopes answer "what did we actually spend?" on tap. There
was no way to drill down from an envelope to its transactions —
answering the question meant scanning the whole Activity feed. Every
envelope row on Safe-to-spend is now a tap target: tapping one filters
the feed to that envelope's own expenses (income, fund entries, and
fund-funded lines belong to no envelope, so they drop out — across
paged-in months too), the selected row tints, and a "Filtering: 🛒
Groceries ✕" chip in the Activity header clears it — as does re-tapping
the envelope, while tapping a different one replaces the filter. A
filtered month with nothing left says so instead of claiming no
activity exists. Frontend-only: the feed already carried category_id
on every expense row, so filtering is a client-side trim of what
`GET /api/budget-month` returns.

v2.12.0 — Over-budget envelopes stop hiding what was spent. An envelope
past its plan showed only the overage ("$46 over"), so answering "what
did we actually spend?" meant filtering the Activity feed by hand. The
row's right-hand label now keeps both figures visible — "$546 of $500 ·
$46 over" — bringing the over-budget state to parity with the
"spent · left" under-budget label. Frontend-only: the label is built in
`envelopeView` from figures `GET /api/budget-month` already returns.

v2.11.0 — Provisional transactions carry their reminder. Some amounts
land wrong on purpose — Lyft consolidates a day's rides into one
charge, bars add tips after settlement — and until now nothing marked
the entry as needing a second look. Migration 0011 adds a `pending`
boolean to `expense_line` and `income_event`; the create and edit
forms gain a Pending checkbox, and a pending row's title wears a
trailing ⚠️ in both activity feeds until the amount is trued up —
unticking the box in the edit form and saving clears it, since the
PUT endpoints are full replaces and pending defaults false. The flag
is a reminder, never an exclusion: pending items still count in
safe-to-spend and every other total, because the money has already
moved and the known amount is a floor. Long row titles now wrap
inside the row instead of pushing it wide, so the suffix never breaks
the feed's layout.

v2.10.0 — Entry mistakes stop requiring SQL. Expenses and income were
append-only (`POST` only), so truing up a provisional transaction —
Lyft consolidating a day's rides into one charge, a bar adding the tip
after settlement — or fixing a typo meant hand-editing SQLite. `PUT`
and `DELETE /api/expenses/{id}` and `/api/income/{id}` revise or
remove the rows in place: they are facts nothing references, so the
append-only rule stays with the balance tables. Edits are full
replaces of the create bodies, `budget_month` included (a prepay can
be reassigned to the right month), and fund-funded expenses never
touch their paired `'spend'` entry — each fund entry snapshots a
balance, so a compensating `'spend'`-source entry is appended instead,
dated today: a full reversal on delete or a funding-source change, a
single delta on a same-fund amount edit, the overdraw guard
re-applied either way. `'spend'` entries already stay out of the
headline, the feed, and the budget-year actual, so corrections never
move safe-to-spend. Activity rows now carry the fields an edit form
pre-fills (category, fund, account, fixed flag, budget month, tax
treatment) — no GET-by-id round trip — and on Safe-to-spend (the
Dashboard feed stays read-only) tapping an expense or income row
expands an inline pre-filled edit form: Save PUTs and refetches
everything the item touches, Delete arms on the first tap ("Tap again
to delete") before removing the row — tap-first, touch-friendly, no
native dialogs. No migration: the schema already had every column.

v2.9.0 — The ETH price is typed once, not once per account. The
Ledger form's `$ / ETH` field used to prefill from the selected
account's own newest entry, so updating two eth-kind accounts on the
same day meant entering the same market price twice. It now prefills
from the newest `unit_price` across all eth-kind accounts — newest
month first, newest as-of date within the month — so saving one eth
account carries the price to the next, including across page reloads,
since the price lives in the ledger. Quantity still prefills from the
selected account's own newest entry, the field stays editable per
save, and each entry keeps snapshotting its own `unit_price`, so
backdating a different price still works. Frontend-only: no API,
schema, or migration changes.

v2.8.0 — Last month's leftover gets a job. Safe-to-spend is
month-scoped, so when a month closed with money left over there was
no good way to record sweeping it into a fund: a plain top-up charged
the new month for money the old month already earned, and the manual
two-row dance inflated gross income and contributions while recording
nothing. `POST /api/funds/{id}/top-up` gains an optional `source` —
`'top_up'` (the default, unchanged) or `'rollover'`, recording the
contribution identically while staying out of the Safe-to-spend
headline, the reconciling activity feed, and the budget-year actual
(all three already filtered on `('monthly_plan', 'top_up')`; tests
now lock the exclusion in) — and `GET /api/budget-month` gains
`rollover_assigned`, the month's assigned total. The Funds & goals
top-up form offers the source choice, Safe-to-spend shows the
leftover line — "July left $1,000 · $600 assigned · $400 unassigned",
ticking to $0 as the money is assigned, over-assignment shown rather
than hidden — and the income form's note drops its promise of an
automatic roll-forward the system never had. No migration:
`fund_entry` has no CHECK constraint on `source`.

v2.7.0 — The activity feed pages forward. Income can fund a future
`budget_month` (the prepay pattern: June pay funds July), but the feed
anchored at the current month and only paged backward, so a
future-funded item was visible only through the API. A mirrored
"August 2026 →"-style button at the top of the shared feed now
prepends future months, one per click, through the existing
`GET /api/budget-month?month=` param — `nextMonth` joins
`previousMonth` as pure string math, forward paging is unbounded into
empty months exactly like the back button (an empty month renders the
"No activity yet" state), and both buttons share the loading disable.
Frontend-only: no API or backend behavior changes.

v2.6.0 — Ledger rows date themselves by month. The Ledger is a
monthly view, but its date column reflected the latest entry's exact
`as_of_date` — a new month read "Jul 1, 2026", then shifted to
"Jul 20, 2026" after an update, implying day-level precision the row
never had. Each row now formats its own `YYYY-MM` month key as
"July 2026", dropping the per-row latest-date derivation entirely.
Display-only: entries keep storing their real `as_of_date`, and no
API or backend behavior changes.

v2.5.0 — The yearly budget report. The monthly discipline is
`annual_target / 12`, and the assumption that under- and over-months
balance out over the year finally has a place to be checked:
`GET /api/budget-year` returns one row per month — planned from the
month-effective spend plan (a mid-year revision splits the year),
actual as discretionary spending plus fund contributions, the
Safe-to-spend definition of money leaving the pool, the variance
(positive = under plan), and a within-year running total. Months
outside data-start → now are null, never zero — the app cannot
distinguish "no data" from "spent nothing", so a partial year stays
visibly partial — and the in-progress month is flagged provisional.
The Budget report view (/report, in the TRACK nav) renders a year
picker over the 12-row table with blank out-of-coverage rows, and the
Dashboard's card row gains a Budget report card — "$1,850 under plan
(4 months)", always through the last complete month, green under and
red over — deep-linking to it.

v2.4.0 — One question instead of two. The spending form's separate
Category and Funded-from selects forced a category onto fund-funded
spending, where it did nothing: the envelope math only counts
discretionary lines, so the pick never moved a bar or the headline —
it only mislabeled the feed. The merged "Paid from" select offers the
month's budget envelopes and the active funds as two optgroups: an
envelope pick posts discretionary spending against that category, a
fund pick posts the fund with no category — the invalid state
(category + fund together) is unrepresentable, enforced by the
ExpenseInput union. In the activity feed, a category-less fund spend
carries its fund's name where the category's would have been
(COALESCE in the budget-month query; historical rows carrying both
keep their category) and resolves its emoji from the funds list,
staying a neutral debit — amber stays reserved for contributions and
releases, and with no envelope a fund spend can never read as a
treat. No backend contract change: ExpenseCreate.category_id was
optional all along.

v2.3.0 — Quick links join the balance ritual. Updating a month's
balances means visiting each institution's website, and those URLs
lived in browser bookmarks, disconnected from the app. Migration 0010
adds the `quick_link` table (label, URL, sort_order) and the
`/api/quick-links` router: list, create, edit, the #79-style reorder
endpoint, and the API's one hard delete — a link is a navigation
utility with no facts attached, so there is no history for a soft flag
to protect. A URL without a scheme gets `https://` prefixed; host,
path, and query are stored verbatim. Settings & data gains a Quick
links card (add, edit, delete, and the same drag-handle reordering as
the account and envelope cards), and the Ledger renders the links
directly below the balance form — one click per site whose balance is
being copied in, each opening in a new tab — hidden until links exist.
Real institution URLs live only in the local database; the public
repo's fixtures use fakes.

v2.2.0 — Accounts and envelopes learn their place. Until now every
list rendered in insertion order (`ORDER BY id`), so the Ledger's
balance form listed accounts in whatever order they were added and
nothing could group related ones or put the frequently updated first.
Migration 0009 adds `sort_order` to `account` and `category`
(backfilled from id, so existing installs keep their order), the list
queries order by it, and `PUT /api/accounts/order` /
`PUT /api/categories/order` persist a reorder — the body must be
exactly the active ids, positions become `sort_order`, and new rows
append at the end rather than jumping to the top. On Settings & data,
every Assets, Liabilities, and Envelopes row gains a grip handle
(@dnd-kit): drag by mouse, touch, or keyboard, and the drop reorders
locally, PUTs the full order, and refetches. Assets and liabilities
reorder independently within their own cards, and the order flows to
the ledger columns, the balance form picker, and the Safe-to-spend
envelopes automatically, since no consumer sorts client-side.

v2.1.0 — Activity rows learn to explain themselves. Both safe-to-spend
forms gain an optional Note, and income rows get a dedicated title:
until now the bold income title *was* the `note` column — the form
hardcoded a per-source note ("Spouse paycheck") — so a real note had
no room without displacing the source from the row. Migration 0008
adds `income_event.source_label` and backfills it from the old
title-style notes, so every existing row keeps its rendered title;
`POST /api/income` accepts and echoes the label, the budget-month
activity payload carries it, and the seed writes its titles there.
The income form keeps its source select and gains an editable Source
title prefilled from the selected option (switching the source
re-prefills it) plus a Note input; the spending form's note titles
the row with the category in the subtitle, the way the feed already
rendered notes. Income rows title by `source_label`, falling back to
the note and then the source, a note joins the subtitle only when it
isn't already serving as the title, and a blank title or note is
omitted from the payload, never sent empty.

v2.0.0 — Planned purchases and the max-affordable solver. The
forecast learns lumpy years: repeated `purchase=year:amount[:delta]`
params drop dated one-off outflows (a house, a car, a gift) onto the
simulation's yearly targets, where the 0% LTCG headroom, the 15%
gross-up, and the 59½ gate price them properly — before this, the
only lever was amortizing a lump into `?spend=`, which never leaves
the 0% bracket and answers a different question. A lump the year
can't deliver is an *unaffordable purchase*, not a run-out: the year
re-sources without it, the verdict stays green, and the response
says how far it missed. One call now also carries the no-purchase
`baseline` (run-out age, age-100 balance, and series) and a
per-purchase `purchase_costs` table (the outcome with just that one
dropped), and the new `GET /api/forecast/max-affordable`
binary-searches the largest lump a year can hold under a chosen
criterion — never runs out by default, `last_to_age=` and
`min_balance_at_100=` as variants — naming whether the year's own
liquidity or long-run longevity binds. The Forecast screen gains the
Planned purchases rows (name / year / amount slider, transient
what-if like every slider), the per-row Max affordable button, the
verdict's baseline delta line, ◆ chart ticks with hatched
forgone-growth caps and "$X short" tooltips, and the "What do the
purchases cost?" card. Everything stays a read-only GET — POST still
means appending config — and persistence (a `planned_purchase` table
plus Settings CRUD) is a deliberate follow-up.

v1.14.1 — Emoji options find a home. The three curated picker lists —
assets, envelopes, funds — move out of `settings.ts` and `funds.ts`
into a shared `emoji.ts`. The lists stay separate on purpose: the same
emoji means different things per domain (⚡ is Ethereum on an asset,
Electric on an envelope), so only their location changes. The account
add form drops its hand-rolled `<select>` for the shared `EmojiSelect`
the envelope and fund forms already use, so every picker picks up
future styling and accessibility fixes from one component. A pure
frontend refactor — no behavior change, no backend or migration
impact.

v1.14.0 — Funds finish their edit path. `PUT /api/funds/{id}` learns to
revise a fund's `name` and `emoji` alongside its monthly plan: the fund
row is a dimension, not a fact — the same reasoning that already makes a
category renameable — so its identity fields are mutable while the
append-only `fund_entry` history stays untouched. A typo in a fund's
name no longer costs the fund. The update is partial rather than a
replace: every field is optional and only those the body carries are
written, so the plan-only body the screen sent before still pauses a
fund, a rename can't coalesce an active plan into a pause, and an
explicit null emoji clears one while an omitted emoji keeps it. The
Funds & goals row Edit form grows a Name input and the same curated
emoji select the new-fund form uses, each prefilled from the fund, and
Save round-trips all three. `target_amount` and `target_date` stay
fixed at creation: `target_date` derives `kind`, so editing it would let
a fund change kind after the fact — a behavior change, not a display
one, and its own issue.

v1.13.0 — The activity feed goes full-history. Fund entries join
expenses and income as the third source in `GET /api/budget-month`'s
activity list — only `monthly_plan` and `top_up` rows, the exact set
the `fund_contributions` headline subtracts, so a fund-funded expense
never lists twice and the feed reconciles with the number above it.
The Dashboard's Recent activity drops its five-item cap: the shared
ActivityFeed renders the full current month under a dated section
header — fund rows on an amber tile with the fund's own emoji, their
amounts signed by the effect on the headline (a contribution parks
money, a release frees it) — and a "← May 2026"-style button pages
earlier months in as their own dated sections through the existing
`?month=` param. Safe-to-spend gains the same feed in an Activity
card below the income form, which sheds its old name: "Add a funding
item" becomes "Add an income item", freeing "Funding" to mean money
parked into funds.

v1.12.0 — The ETH bucket earns its own growth rate. The `assumption`
table's dormant `eth_growth_pct` — editable in Settings but consumed
by nothing — finally drives the simulation: `simulate_forecast` grows
the ETH bucket at its own nominal rate minus inflation (null keeps
the blended real rate, and a rate at or below −100% real empties the
bucket rather than inverting it), `GET /api/forecast` resolves
`?eth_growth_pct=` from the query, then the assumptions row, and
echoes the resolved value, and the Forecast Assumptions card gains an
ETH growth slider spanning ETH's actual nine-year yearly range (−85%
to +470%, widened further so any stored rate stays reachable) —
transient what-if like every other slider; Settings stays the only
write path. The sensitivity table re-simulates at the resolved rate
automatically.

v1.11.0 — The Guardrails anchor becomes editable. The Assumptions card
gains "Initial rate %" and "Guardrail band %" fields beside the planned
spend: saving appends a new effective-dated `spend_plan` row through
the existing single write path, so a database populated entirely
through the UI can finally light up the Guardrails screen. The fields
take percentages for the stored fractions (2.94 ↔ 0.0294), preview the
derived guardrails — initial rate × (1 ± band) — live under the
fields, and read back in the card's summary; a blank rate clears the
anchor, returning Guardrails to its empty state, and a blank band
falls back to the schema's ±20% default. The Guardrails empty state
now links to the Assumptions card instead of describing a screen that
couldn't set the rate. Frontend-only: `POST /api/spend-plan` accepted
both columns all along.

v1.10.0 — One-time fund top-ups and releases. Funds gain the one-off
sibling of the automatic monthly contribution:
`POST /api/funds/{id}/top-up` appends a `fund_entry` with the delta as
its contribution and `source = 'top_up'` — the new balance is computed
server-side from the latest entry, so nobody types an absolute figure —
and the budget month counts top-ups in `fund_contributions` alongside
the monthly plans, so parking money trims safe-to-spend the moment it
lands. A negative amount is a partial release, raising the headline
back: releasing more than the fund holds is a 422, the mirror of the
overdraw guard on fund-funded expenses, while topping up past the
month's remaining headline stays allowed, like overspending everywhere
else. Each Funds & goals row gains a Top up button with an inline
$ amount input beside Edit and Archive — a negative amount releases
back to spendable.

v1.9.0 — Monthly funding learns to stop. The lazy catch-up no longer
funds past 100%: each due month contributes from the fund's balance
as of that 1st, the crossing month is capped at the remaining amount
so the fund lands exactly on target, and a fund at or past target
receives nothing — so a fully funded goal stops parking money and
stops trimming safe-to-spend. Months spent at target are forgiven
rather than owed: a drawdown resumes funding from its own month
forward instead of backfilling rows dated before the spend that the
date-ordered balance query would never see. Open-ended funds keep
funding at full pace, and a goal's target date stays a deadline, not
a kill switch. Funds also gain their first edit path:
`PUT /api/funds/{id}` revises the monthly plan in place (the fund row
is a dimension — entries and history untouched), a null/0 plan pauses
funding without archiving, and each Funds & goals row gains an Edit
button with an inline $ / month input beside Archive.

v1.8.0 — The forecast grows up with its owner. The simulation's start
age is no longer a hardcoded 38: the backend derives the current age
from a sanitized `BIRTHDATE` constant (January 1, 1988 — deliberately
not a real birthday; the repo is public) and passes it into the
engine, the response echoes `start_age`, and the sourcing API's
`?age=` defaults to the same derived age — the Withdrawals screen
drops its client-side `DEFAULT_AGE`. The horizon extends from 95 to
100 and the verdict balance moves with it (`balance_at_90` →
`balance_at_100` through the engine, API, and frontend), while the
green/red verdict threshold stays at 90 — lasting into one's 90s
still reads as success. The chart stops sampling twelve 5-year
columns: one bar per simulated year from the current age to 100,
axis labels thinned to every fifth age, and each bar carries a hover
tooltip with the age, its calendar year, and the exact ETH,
brokerage, 401(k), and Social Security dollar breakdown. The bridge
card's "Need to cover" years are now computed as 59½ minus the start
age instead of a literal 21.5.

v1.7.0 — Fund balances finally move. Spending funded from a fund now
draws it down: the expense appends a 'spend' `fund_entry` (balance
minus amount, negative contribution, dated the transaction) in the
same transaction, and overdrawing a fund is a 422. Fund-funded
expenses leave safe-to-spend and the envelope bars alone — migration
0006 filters `v_budget_month`'s spent totals to discretionary lines
and adds `fund_spent` — and monthly plans fund themselves: with no
scheduler in the stack, reading the funds or the budget month applies
each active fund's `monthly_plan` as idempotent catch-up contributions
dated the 1st of each missed month (migration 0007 adds
`fund_entry.source`; fund creation anchors the schedule with a zero
entry), and the month's automatic contributions count against the
headline: `safe_to_spend = baseline − fund_contributions −
total_spent`, because money moved into a fund is parked, not
spendable. The Safe-to-spend screen refetches the funds list after
adding a spending item so the drawdown shows immediately.

v1.6.0 — Safe-to-spend funds card. The hero formula's money-in-funds
term is no longer invisible on the screen where spending decisions
happen: a "Money in funds" card sits under the monthly envelopes with
the total parked in its header and one row per active fund — emoji-led
name, available balance, and "$X / mo" plan, blank for a fund with no
monthly plan. Frontend-only: the card reads the `GET /api/funds` list
the screen already fetches for the "Funded from" options, and the new
`fundRows` view-model reuses the same emoji-name and `$` formatting
helpers as every other fund surface.

v1.5.0 — Fund archiving. Funds & goals gain the retirement path
envelopes got in v1.1.0: `POST /api/funds/{id}/archive` flips the
existing `fund.active` flag and appends a final zeroing `fund_entry`
dated at archive time (skipped when the balance is already zero, so
archiving twice appends nothing), releasing the parked balance back
to spendable while the append-only history stays honest. Archived
funds drop out of the Funds & goals screen, the dashboard "parked
across N funds" total, and the safe-to-spend "Funded from" options;
past expense lines keep their `fund_id`. Each fund card gains an
Archive ghost button — the button style is now a shared component —
that posts the archive and refetches the list.

v1.4.0 — Fund emojis. Funds & goals join accounts and categories in
carrying a user-chosen emoji: migration 0005 adds a nullable `emoji`
column to `fund` (backfilling the seed funds by name), `GET` and
`POST /api/funds` expose and accept it, and the new-fund form gains
a curated fund-themed emoji select. Fund cards on Funds & goals and
the safe-to-spend "Funded from" options now render `emoji + name`
like the Category picker already did; a fund without an emoji keeps
its plain name. Existing funds stay emoji-less for now — there is no
fund edit endpoint yet (#53 tracks the fund lifecycle).

v1.3.0 — Account classification. Accounts created through the UI can
finally participate in the planner: `PUT /api/accounts/{id}` sets
kind, tax treatment, the investable flag, withdrawal priority, and
access age in place (a liability can never be investable or
prioritized), and the Settings Assets rows gain a per-row Edit with
those fields, prefilled from the account. The three Plan pages'
empty states now fetch the accounts and tell apart "config and
balances missing" from "no accounts classified", pointing at the
account Edit instead of Ledger entries when classification is the
real blocker — on a fresh install every account used to sit at the
net-worth-only defaults, leaving Guardrails, Withdrawal sourcing,
and the Longevity forecast permanently null with copy that sent the
user to enter more balances.

v1.2.0 — Ledger backdating. The balance form gains an "As of" date
input (default today), passed through to `POST /api/balance-entries`
as `as_of_date`, so historical balances can be entered from the UI —
backfilling a fresh install's sparkline and YoY figure, or catching up
a missed month, no longer needs curl or the interactive docs. The date
sticks across saves and account switches so a backfill month can be
entered account by account. No backend changes: the append-only model
already handles out-of-order rows — `v_account_monthly` picks the
latest row per account per month and carry-forward fills the gaps.

v1.1.1 — Bug fix: the header net-worth readout now refreshes as soon
as an account is added or deactivated on Settings & data. The Settings
account handlers refresh the net-worth context the way a Ledger save
already did, so a fresh install no longer shows the `$—` placeholder
(or a stale figure) until a hard reload.

v1.1.0 — Envelope rename & archive. Envelopes are no longer immutable
after creation: `PUT /api/categories/{id}` renames an envelope's name
and emoji in place (the category row is a dimension, so plans and
expense lines keep their history), and
`POST /api/categories/{id}/archive` soft-removes one via the existing
`active` flag — it drops out of Settings and the budget month while
its spending keeps counting and its name frees up for reuse. The
Settings Envelopes card's per-row Edit now covers name, emoji, and
planned amount (only what actually changed is sent), and each row
gains an Archive button.

v1.0.0 — Asset & liability management. Accounts are no longer
seed-only: `POST /api/accounts` creates an asset or liability — name,
emoji, and an initial balance entry dated today — and
`POST /api/accounts/{id}/deactivate` soft-removes one with its history
intact. Settings replaces the mixed Accounts & buckets card with
separate Assets and Liabilities cards (add form, curated emoji select,
per-row Deactivate; fund rows moved off to Funds & Goals). The Ledger's
fixed-field form becomes an account picker — one value input, or
quantity + $/ETH for the ETH account — the table grows one column per
active account, and migration 0004 makes the SQL views carry balances
forward: a month's balance is the latest entry on or before that
month's end, so single-entry accounts like Home keep counting in every
later month.

v0.16.0 — Responsive layout. The frontend is now mobile-first rather
than a fixed ~1180px desktop shell. The capped main column is centered
(`mx-auto`) so ultra-wide screens no longer leave a right-side dead
zone, and its padding tightens on small screens. Every view and form
grid stacks into a single column below its breakpoint (`sm`/`lg`), the
net-worth and Safe-to-spend hero figures scale down on narrow screens,
and the 248px sidebar collapses below `lg` behind a hamburger button in
the header that opens it as a slide-over drawer (closing on navigation
or a backdrop tap).

v0.15.0 — Envelope management. Spending categories can now be created
and revised on a real database, not just seeded: `POST /api/categories`
inserts the category with its initial effective-dated plan row
(blank/duplicate active names and negative amounts rejected), and
`POST /api/categories/{id}/plan` appends a plan revision — the
append-only pattern, with an id tiebreak so same-month revisions
resolve to the latest row. The Settings & data screen gains the
Envelopes card (see [Screens](docs/screens.md)): the envelope list with
per-row planned-amount edits and an add form with a curated emoji
select. New envelopes flow into Safe-to-spend, the envelope bars, and
the budget-month math with no further wiring.

v0.14.0 — Longevity forecast. The third and final Plan engine lands:
a pure, typed year-by-year simulation in `engine/forecast.py` — ages
38 through 95 in today's dollars, buckets grown by the real rate,
each year's need reduced by Social Security and staking income and
withdrawn through the sourcing waterfall, so the 0% LTCG headroom
and the 59½ gate apply every simulated year — exposed through
`GET /api/forecast` with transient override params and a
2–6%-of-net-worth sensitivity table. The Longevity forecast screen
replaces the last stub (see [Screens](docs/screens.md)): the verdict hero,
the bridge-to-59½ card, the balance-by-bucket chart, the sensitivity
table, and live assumptions sliders with the editable Social
Security panel. The Dashboard's Longevity card now reads the same
simulation, completing the dashboard — every card is live. This
closes out the design handoff's screen list.

v0.13.0 — Withdrawal sourcing. The second Plan engine lands: a pure,
typed waterfall in `engine/sourcing.py` — target net spend minus
non-portfolio income, then ETH inside the 0% LTCG headroom, taxable
brokerage, and the age-gated 401(k), each step grossed up from basis
and the year's brackets, solving for net spendable rather than a flat
per-bucket rate — exposed through `GET /api/sourcing?age=&spend=`.
The Withdrawal sourcing screen replaces its stub (see
[Screens](docs/screens.md)): the sequencing waterfall with per-step amounts
and tax detail, age and what-if spend inputs re-evaluated
server-side, a shortfall banner when the gap goes unfilled, and the
bucket-rule cards. Deliberately federal-only and one-pass in v1 (no
state tax, no NIIT); the longevity forecast consumes this engine
next.

v0.12.1 — Bug fix: SQLite connections are now opened with
`check_same_thread=False`, so a request's connection can be opened,
used, and closed on different FastAPI threadpool threads. Concurrent
dashboard API calls no longer hit intermittent 500s from
`sqlite3.ProgrammingError`; each connection still serves exactly one
request at a time.

v0.12.0 — Guardrails. The first Plan engine lands: a pure, typed
Guyton-Klinger module in `engine/guardrails.py` (the ±band around the
stored at-retirement rate is the trigger, the ~10% change is the
response) exposed through `GET /api/guardrails`, which evaluates the
plan's annual target — or a `?spend=` what-if — against the latest
month's investable total. The Guardrails screen replaces its stub
(see [Screens](docs/screens.md)): KPIs, the three-zone Cut / Hold / Raise
band with a marker at the current rate, the recommendation banner,
band-derived spend slider, and raise/cut trigger cards; the
Dashboard's Spend guardrail card now reads the same evaluation live.
Planning config, the Dashboard v2 landing view, the Funds & goals
screen, the Safe-to-spend screen, the budget API, the Ledger entries
screen, the balances API, seed data, the append-only schema
(migrations at startup), the typed SQLite connection module, and the
app shell landed in earlier releases. No remaining roadmap items —
the design handoff is fully implemented.
