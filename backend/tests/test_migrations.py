import sqlite3

import pytest

from sereno.db.migrations import MIGRATIONS_DIR, migrate


@pytest.fixture
def conn():
    conn = sqlite3.connect(":memory:")
    yield conn
    conn.close()


def test_applies_numbered_files_in_order(conn, tmp_path):
    # Written out of order on purpose; the runner must sort by filename.
    (tmp_path / "0002_second.sql").write_text("INSERT INTO log (entry) VALUES ('second');")
    (tmp_path / "0001_first.sql").write_text(
        "CREATE TABLE log (entry TEXT); INSERT INTO log (entry) VALUES ('first');"
    )
    applied = migrate(conn, tmp_path)
    assert applied == ["0001_first.sql", "0002_second.sql"]
    entries = [row[0] for row in conn.execute("SELECT entry FROM log")]
    assert entries == ["first", "second"]


def test_records_applied_migrations(conn, tmp_path):
    (tmp_path / "0001_first.sql").write_text("CREATE TABLE t (x);")
    migrate(conn, tmp_path)
    rows = conn.execute("SELECT name, applied_at FROM schema_migration").fetchall()
    assert [name for name, _ in rows] == ["0001_first.sql"]
    assert all(applied_at for _, applied_at in rows)


def test_second_run_is_a_noop(conn, tmp_path):
    (tmp_path / "0001_first.sql").write_text("CREATE TABLE t (x);")
    assert migrate(conn, tmp_path) == ["0001_first.sql"]
    assert migrate(conn, tmp_path) == []


def test_new_file_applied_on_next_run(conn, tmp_path):
    (tmp_path / "0001_first.sql").write_text("CREATE TABLE t (x);")
    migrate(conn, tmp_path)
    (tmp_path / "0002_second.sql").write_text("CREATE TABLE u (y);")
    assert migrate(conn, tmp_path) == ["0002_second.sql"]
    names = [row[0] for row in conn.execute("SELECT name FROM schema_migration ORDER BY name")]
    assert names == ["0001_first.sql", "0002_second.sql"]


def test_empty_directory_applies_nothing(conn, tmp_path):
    assert migrate(conn, tmp_path) == []


def test_account_emoji_backfills_existing_seed_accounts(conn, tmp_path):
    # A database migrated before 0003 existed, already holding the
    # seed-named accounts, gets its emojis backfilled by name.
    for name in ("0001_initial_schema.sql", "0002_category_plan.sql"):
        (tmp_path / name).write_text((MIGRATIONS_DIR / name).read_text())
    migrate(conn, tmp_path)
    conn.execute("INSERT INTO account (name, kind) VALUES ('Ethereum', 'eth')")
    conn.execute(
        "INSERT INTO account (name, kind, is_liability) VALUES ('Mortgage', 'mortgage', 1)"
    )
    emoji_migration = "0003_account_emoji.sql"
    (tmp_path / emoji_migration).write_text((MIGRATIONS_DIR / emoji_migration).read_text())
    assert migrate(conn, tmp_path) == [emoji_migration]
    emojis = dict(conn.execute("SELECT name, emoji FROM account"))
    assert emojis == {"Ethereum": "⚡", "Mortgage": "🏡"}


def test_income_source_label_backfills_from_note(conn, tmp_path):
    # A database migrated before 0008 existed holds title-style income notes
    # ("Spouse paycheck" — the seed's and the income form's hardcoded style),
    # so the new source_label column takes them over and note empties out,
    # keeping every row's rendered title unchanged.
    for name in (
        "0001_initial_schema.sql",
        "0002_category_plan.sql",
        "0003_account_emoji.sql",
        "0004_carry_forward_views.sql",
        "0005_fund_emoji.sql",
        "0006_budget_month_fund_spend.sql",
        "0007_fund_entry_source.sql",
    ):
        (tmp_path / name).write_text((MIGRATIONS_DIR / name).read_text())
    migrate(conn, tmp_path)
    conn.execute(
        "INSERT INTO income_event (txn_date, budget_month, source, amount, note)"
        " VALUES ('2026-05-27', '2026-06', 'paycheck', 2400, 'Spouse paycheck')"
    )
    conn.execute(
        "INSERT INTO income_event (txn_date, budget_month, source, amount, note)"
        " VALUES ('2026-06-15', '2026-06', 'interest', 12.34, NULL)"
    )
    label_migration = "0008_income_source_label.sql"
    (tmp_path / label_migration).write_text((MIGRATIONS_DIR / label_migration).read_text())
    assert migrate(conn, tmp_path) == [label_migration]
    rows = conn.execute("SELECT source_label, note FROM income_event ORDER BY id").fetchall()
    assert rows == [("Spouse paycheck", None), (None, None)]


def test_sort_order_backfills_from_id(conn, tmp_path):
    # A database migrated before 0009 existed keeps its insertion order:
    # sort_order takes over each row's id, so accounts and envelopes render
    # exactly as they did when the lists were ordered by id alone.
    for name in (
        "0001_initial_schema.sql",
        "0002_category_plan.sql",
        "0003_account_emoji.sql",
        "0004_carry_forward_views.sql",
        "0005_fund_emoji.sql",
        "0006_budget_month_fund_spend.sql",
        "0007_fund_entry_source.sql",
        "0008_income_source_label.sql",
    ):
        (tmp_path / name).write_text((MIGRATIONS_DIR / name).read_text())
    migrate(conn, tmp_path)
    conn.execute("INSERT INTO account (name, kind) VALUES ('Ethereum', 'eth')")
    conn.execute(
        "INSERT INTO account (name, kind, is_liability) VALUES ('Mortgage', 'mortgage', 1)"
    )
    conn.execute("INSERT INTO category (name) VALUES ('Groceries')")
    conn.execute("INSERT INTO category (name) VALUES ('Dining out')")
    sort_migration = "0009_sort_order.sql"
    (tmp_path / sort_migration).write_text((MIGRATIONS_DIR / sort_migration).read_text())
    assert migrate(conn, tmp_path) == [sort_migration]
    accounts = conn.execute("SELECT id, sort_order FROM account ORDER BY id").fetchall()
    assert accounts == [(1, 1), (2, 2)]
    categories = conn.execute("SELECT id, sort_order FROM category ORDER BY id").fetchall()
    assert categories == [(1, 1), (2, 2)]


def test_quick_link_table_holds_labeled_urls(conn):
    # Quick links are user-managed navigation rows (a label, a URL, a place
    # in the list). 0010 creates the table empty — a new table, so unlike
    # 0009 there is nothing to backfill and sort_order is NOT NULL from the
    # start: every insert sets it explicitly.
    migrate(conn)
    conn.execute(
        "INSERT INTO quick_link (label, url, sort_order)"
        " VALUES ('Chase', 'https://chaseonline.chase.com/MyAccounts.aspx', 1)"
    )
    rows = conn.execute("SELECT label, url, sort_order FROM quick_link").fetchall()
    assert rows == [("Chase", "https://chaseonline.chase.com/MyAccounts.aspx", 1)]


def test_unique_monthly_plan_index_rejects_a_racing_duplicate(conn):
    # Two first-of-month requests racing the monthly catch-up can both
    # conclude the month is due and both insert its contribution; 0012's
    # partial unique index makes the second row impossible at the schema
    # level, where a race can't dodge it.
    migrate(conn)
    conn.execute("INSERT INTO fund (name, kind) VALUES ('Emergency fund', 'sinking')")
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
        " VALUES (1, '2026-08-01', 10500, 500, 'monthly_plan')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
            " VALUES (1, '2026-08-01', 11000, 500, 'monthly_plan')"
        )


def test_unique_monthly_plan_index_leaves_other_sources_unconstrained(conn):
    # The index is partial on purpose: same-fund same-date duplicates of
    # every other kind are real usage — two Correct-balance restatements
    # (NULL source), two top-ups, or two fund-funded spends in a day.
    migrate(conn)
    conn.execute("INSERT INTO fund (name, kind) VALUES ('Emergency fund', 'sinking')")
    for source in (None, "top_up", "spend"):
        for _ in range(2):
            conn.execute(
                "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
                " VALUES (1, '2026-08-01', 10500, 0, ?)",
                (source,),
            )
    (count,) = conn.execute("SELECT COUNT(*) FROM fund_entry").fetchone()
    assert count == 6


_PRE_CENTS_MIGRATIONS = (
    "0001_initial_schema.sql",
    "0002_category_plan.sql",
    "0003_account_emoji.sql",
    "0004_carry_forward_views.sql",
    "0005_fund_emoji.sql",
    "0006_budget_month_fund_spend.sql",
    "0007_fund_entry_source.sql",
    "0008_income_source_label.sql",
    "0009_sort_order.sql",
    "0010_quick_links.sql",
    "0011_pending_flag.sql",
    "0012_unique_monthly_plan.sql",
)


def _seed_drifted_dollars(conn):
    """A pre-0013 database as issue #112 describes it: every money column a
    float, the fund_entry chain carrying real representation drift."""
    conn.execute("INSERT INTO account (name, kind) VALUES ('Chase checking', 'cash')")
    conn.execute(
        "INSERT INTO balance_entry (account_id, as_of_date, balance_usd)"
        " VALUES (1, '2026-06-01', 12500.5)"
    )
    conn.execute("INSERT INTO category (name) VALUES ('Groceries')")
    conn.execute(
        "INSERT INTO category_plan (category_id, effective_month, planned)"
        " VALUES (1, '2026-06', 650.0)"
    )
    conn.execute(
        "INSERT INTO fund (name, kind, target_amount, monthly_plan)"
        " VALUES ('Emergency fund', 'sinking', 10000.0, 250.75)"
    )
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
        " VALUES (1, '2026-06-05', 99.32999999999997, -74.95, 'spend')"
    )
    conn.execute(
        "INSERT INTO expense_line (txn_date, budget_month, category_id, amount)"
        " VALUES ('2026-06-05', '2026-06', 1, 74.95)"
    )
    conn.execute(
        "INSERT INTO income_event (txn_date, budget_month, source, amount)"
        " VALUES ('2026-05-27', '2026-06', 'paycheck', 2400.5)"
    )


def test_money_in_cents_converts_ledger_dollars_to_integer_cents(conn, tmp_path):
    # A database migrated before 0013 stores ledger money as drifted floats;
    # the migration converts all eight money columns to ROUND(value * 100)
    # integer cents — healing the drift the append-only chains accumulated —
    # while quantity, unit price, and cost basis stay fractional dollars.
    for name in _PRE_CENTS_MIGRATIONS:
        (tmp_path / name).write_text((MIGRATIONS_DIR / name).read_text())
    migrate(conn, tmp_path)
    _seed_drifted_dollars(conn)
    conn.execute("INSERT INTO account (name, kind) VALUES ('Ethereum', 'eth')")
    conn.execute(
        "INSERT INTO balance_entry (account_id, as_of_date, balance_usd,"
        " quantity, unit_price, cost_basis)"
        " VALUES (2, '2026-06-01', 30117.278174999998, 12.0459, 2500.25, 21000.5)"
    )
    cents_migration = "0013_money_in_cents.sql"
    (tmp_path / cents_migration).write_text((MIGRATIONS_DIR / cents_migration).read_text())
    assert migrate(conn, tmp_path) == [cents_migration]
    converted = {
        ("balance_entry", "balance_usd"): 1250050,
        ("category_plan", "planned"): 65000,
        ("fund", "target_amount"): 1000000,
        ("fund", "monthly_plan"): 25075,
        ("fund_entry", "balance"): 9933,
        ("fund_entry", "contribution"): -7495,
        ("expense_line", "amount"): 7495,
        ("income_event", "amount"): 240050,
    }
    for (table, column), cents in converted.items():
        value, storage = conn.execute(
            f"SELECT {column}, typeof({column}) FROM {table} ORDER BY rowid LIMIT 1"  # noqa: S608
        ).fetchone()
        assert (value, storage) == (cents, "integer"), f"{table}.{column}"
    eth = conn.execute(
        "SELECT balance_usd, quantity, unit_price, cost_basis FROM balance_entry"
        " WHERE account_id = 2"
    ).fetchone()
    assert tuple(eth) == (3011728, 12.0459, 2500.25, 21000.5)


def test_money_in_cents_rebuilds_views_and_keeps_the_monthly_plan_index(conn, tmp_path):
    # The table rebuild drops and recreates the three money views — which
    # now sum cents — and must not lose 0012's racing-duplicate guard.
    for name in _PRE_CENTS_MIGRATIONS:
        (tmp_path / name).write_text((MIGRATIONS_DIR / name).read_text())
    migrate(conn, tmp_path)
    _seed_drifted_dollars(conn)
    cents_migration = "0013_money_in_cents.sql"
    (tmp_path / cents_migration).write_text((MIGRATIONS_DIR / cents_migration).read_text())
    migrate(conn, tmp_path)
    assert conn.execute("SELECT net_worth FROM v_net_worth").fetchone()[0] == 1250050
    funded_in, total_spent = conn.execute(
        "SELECT funded_in, total_spent FROM v_budget_month"
    ).fetchone()
    assert (funded_in, total_spent) == (240050, 7495)
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
        " VALUES (1, '2026-08-01', 10500, 500, 'monthly_plan')"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO fund_entry (fund_id, as_of_date, balance, contribution, source)"
            " VALUES (1, '2026-08-01', 11000, 500, 'monthly_plan')"
        )


def test_fund_emoji_backfills_existing_seed_funds(conn, tmp_path):
    # A database migrated before 0005 existed, already holding the
    # seed-named funds, gets its emojis backfilled by name.
    for name in (
        "0001_initial_schema.sql",
        "0002_category_plan.sql",
        "0003_account_emoji.sql",
        "0004_carry_forward_views.sql",
    ):
        (tmp_path / name).write_text((MIGRATIONS_DIR / name).read_text())
    migrate(conn, tmp_path)
    conn.execute("INSERT INTO fund (name, kind) VALUES ('Emergency fund', 'sinking')")
    conn.execute("INSERT INTO fund (name, kind) VALUES ('Bike fund', 'goal')")
    emoji_migration = "0005_fund_emoji.sql"
    (tmp_path / emoji_migration).write_text((MIGRATIONS_DIR / emoji_migration).read_text())
    assert migrate(conn, tmp_path) == [emoji_migration]
    emojis = dict(conn.execute("SELECT name, emoji FROM fund"))
    assert emojis == {"Emergency fund": "🚨", "Bike fund": "🚲"}


def test_mortgage_table_holds_effective_dated_terms(conn):
    # 0014 adds the mortgage config table: an effective-dated row per
    # revision, linked to the liability account whose ledger balance the
    # payoff is solved from. Extra principal and escrow default to zero, so
    # a plain mortgage is three fields.
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    conn.execute(
        "INSERT INTO account (name, kind, is_liability) VALUES ('Mortgage', 'mortgage', 1)"
    )
    conn.execute(
        "INSERT INTO mortgage (effective_date, account_id, annual_rate, monthly_pi)"
        " VALUES ('2026-01-01', 1, 0.03, 1075)"
    )
    row = conn.execute(
        "SELECT id, effective_date, account_id, annual_rate, monthly_pi,"
        " monthly_extra, monthly_escrow FROM mortgage"
    ).fetchone()
    assert tuple(row) == (1, "2026-01-01", 1, 0.03, 1075, 0, 0)


def test_mortgage_rows_require_a_real_account_and_the_core_terms(conn):
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    conn.execute(
        "INSERT INTO account (name, kind, is_liability) VALUES ('Mortgage', 'mortgage', 1)"
    )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO mortgage (effective_date, account_id, annual_rate, monthly_pi)"
            " VALUES ('2026-01-01', 99, 0.03, 1075)"
        )
    for columns, values in (
        ("effective_date, account_id, annual_rate", "'2026-01-01', 1, 0.03"),
        ("effective_date, account_id, monthly_pi", "'2026-01-01', 1, 1075"),
        ("account_id, annual_rate, monthly_pi", "1, 0.03, 1075"),
    ):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(f"INSERT INTO mortgage ({columns}) VALUES ({values})")  # noqa: S608


def test_spend_band_tables_hold_a_versioned_schedule(conn):
    # 0015 adds the spend band schedule: a version row per save — so two
    # saves on the same day stay distinct, and a version with no bands
    # is a real "back to flat" — with the band rows hanging off it.
    # end_year NULL means open-ended (the final band); note is the
    # rationale that keeps a plan re-readable months later.
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    conn.execute("INSERT INTO spend_band_version (effective_date) VALUES ('2026-08-26')")
    conn.execute(
        "INSERT INTO spend_band (version_id, start_year, end_year, annual_amount, note)"
        " VALUES (1, 2030, 2044, 55000, 'peak travel years')"
    )
    conn.execute(
        "INSERT INTO spend_band (version_id, start_year, annual_amount) VALUES (1, 2045, 38000)"
    )
    rows = conn.execute(
        "SELECT id, version_id, start_year, end_year, annual_amount, note"
        " FROM spend_band ORDER BY id"
    ).fetchall()
    assert [tuple(row) for row in rows] == [
        (1, 1, 2030, 2044, 55000, "peak travel years"),
        (2, 1, 2045, None, 38000, None),
    ]


def test_drawdown_start_joins_the_spend_plan(conn):
    # 0016 adds drawdown_start — the effective-dated moment real drawdown
    # begins, set once — and initial_rate_stamped, marking the plan row
    # whose anchor rate was captured from actuals rather than hand-set.
    # Both are additive: existing rows read as hand-set, no drawdown date.
    migrate(conn)
    conn.execute(
        "INSERT INTO spend_plan (effective_date, annual_target, initial_rate, drawdown_start)"
        " VALUES ('2026-08-26', 45000, 0.0294, '2028-01-01')"
    )
    row = conn.execute(
        "SELECT effective_date, annual_target, initial_rate, guardrail_band,"
        " drawdown_start, initial_rate_stamped FROM spend_plan"
    ).fetchone()
    assert tuple(row) == ("2026-08-26", 45000, 0.0294, 0.2, "2028-01-01", 0)


def test_anchor_mode_keeps_existing_plans_stamping_at_drawdown(conn, tmp_path):
    # A database migrated before 0023 existed holds plans that never
    # named an anchor mode. They keep today's behaviour — the anchor is
    # re-stamped from actuals when drawdown begins — so nothing changes
    # until someone sets the mode to fixed.
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if sql_file.name < "0023":
            (tmp_path / sql_file.name).write_text(sql_file.read_text())
    migrate(conn, tmp_path)
    conn.execute(
        "INSERT INTO spend_plan (effective_date, annual_target, initial_rate)"
        " VALUES ('2026-08-26', 45000, 0.04)"
    )
    migration = "0023_anchor_mode.sql"
    (tmp_path / migration).write_text((MIGRATIONS_DIR / migration).read_text())
    assert migrate(conn, tmp_path) == [migration]
    row = conn.execute("SELECT initial_rate, anchor_mode FROM spend_plan").fetchone()
    assert tuple(row) == (0.04, "stamp_at_drawdown")


def test_bridge_settings_default_on_existing_plans(conn, tmp_path):
    # A database migrated before 0024 existed holds plans with no bridge
    # settings. They read no explicit floor — the mandatory envelopes
    # stand in — and the default coverage thresholds: cut below 1.00
    # (the plan is not covered at zero real growth), raise above 1.50.
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if sql_file.name < "0024":
            (tmp_path / sql_file.name).write_text(sql_file.read_text())
    migrate(conn, tmp_path)
    conn.execute(
        "INSERT INTO spend_plan (effective_date, annual_target) VALUES ('2026-08-26', 45000)"
    )
    migration = "0024_bridge_guardrail.sql"
    (tmp_path / migration).write_text((MIGRATIONS_DIR / migration).read_text())
    assert migrate(conn, tmp_path) == [migration]
    row = conn.execute(
        "SELECT floor_annual, bridge_raise_coverage, bridge_cut_coverage FROM spend_plan"
    ).fetchone()
    assert tuple(row) == (None, 1.5, 1.0)


def test_spend_band_rows_require_a_real_version_and_the_core_fields(conn):
    conn.execute("PRAGMA foreign_keys = ON")
    migrate(conn)
    conn.execute("INSERT INTO spend_band_version (effective_date) VALUES ('2026-08-26')")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO spend_band (version_id, start_year, annual_amount)"
            " VALUES (99, 2030, 55000)"
        )
    for columns, values in (
        ("start_year, annual_amount", "2030, 55000"),
        ("version_id, annual_amount", "1, 55000"),
        ("version_id, start_year", "1, 2030"),
    ):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(f"INSERT INTO spend_band ({columns}) VALUES ({values})")  # noqa: S608
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO spend_band_version (id) VALUES (2)")


def test_state_tax_columns_join_the_tax_param(conn):
    # 0020 adds the state schedule beside the federal one: a JSON bracket
    # table, the state's own standard deduction, and a flat exemption
    # credit. All three are additive and nullable — an existing year
    # reads as "no state schedule entered", never as a zero-rate state.
    migrate(conn)
    conn.execute(
        "INSERT INTO tax_param (tax_year, ltcg_0_ceiling, state_brackets,"
        " state_std_deduction, state_exemption_credit)"
        ' VALUES (2026, 98900, \'[{"rate": 0.01, "upto": 21512}]\', 11080, 298)'
    )
    conn.execute("INSERT INTO tax_param (tax_year, ltcg_0_ceiling) VALUES (2027, 99000)")
    rows = conn.execute(
        "SELECT tax_year, state_treatment, state_brackets, state_std_deduction,"
        " state_exemption_credit FROM tax_param ORDER BY tax_year"
    ).fetchall()
    assert [tuple(row) for row in rows] == [
        (2026, "CA_ordinary", '[{"rate": 0.01, "upto": 21512}]', 11080, 298),
        (2027, "CA_ordinary", None, None, None),
    ]


def test_fund_entries_link_to_the_row_behind_them(conn):
    # 0021 points each fund entry back at the expense or income row that
    # caused it, so the fund log can label a draw. The link is nullable:
    # existing entries stay unlinked until the post-deploy backfill.
    migrate(conn)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("INSERT INTO fund (id, name, kind) VALUES (1, 'Car', 'sinking')")
    conn.execute(
        "INSERT INTO expense_line (id, txn_date, budget_month, amount, funded_from, fund_id)"
        " VALUES (7, '2026-09-03', '2026-09', 3220, 'fund', 1)"
    )
    conn.execute(
        "INSERT INTO income_event (id, txn_date, budget_month, source, amount,"
        " drawn_from_fund_id) VALUES (8, '2026-09-01', '2026-09', 'transfer_in', 50000, 1)"
    )
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, source, expense_id)"
        " VALUES (1, '2026-09-03', 100, 'spend', 7)"
    )
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, source, income_id)"
        " VALUES (1, '2026-09-01', 200, 'spend', 8)"
    )
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance) VALUES (1, '2026-08-01', 0)"
    )
    rows = conn.execute("SELECT expense_id, income_id FROM fund_entry ORDER BY id").fetchall()
    assert [tuple(row) for row in rows] == [(7, None), (None, 8), (None, None)]


def test_deleting_a_linked_row_keeps_the_entry_and_clears_the_link(conn):
    # A hard delete of an expense or income row must not fail on the
    # entries that point at it — the history stays, the link goes NULL.
    migrate(conn)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("INSERT INTO fund (id, name, kind) VALUES (1, 'Car', 'sinking')")
    conn.execute(
        "INSERT INTO expense_line (id, txn_date, budget_month, amount, funded_from, fund_id)"
        " VALUES (7, '2026-09-03', '2026-09', 3220, 'fund', 1)"
    )
    conn.execute(
        "INSERT INTO income_event (id, txn_date, budget_month, source, amount,"
        " drawn_from_fund_id) VALUES (8, '2026-09-01', '2026-09', 'transfer_in', 50000, 1)"
    )
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, source, expense_id)"
        " VALUES (1, '2026-09-03', 100, 'spend', 7)"
    )
    conn.execute(
        "INSERT INTO fund_entry (fund_id, as_of_date, balance, source, income_id)"
        " VALUES (1, '2026-09-01', 200, 'spend', 8)"
    )
    conn.execute("DELETE FROM expense_line WHERE id = 7")
    conn.execute("DELETE FROM income_event WHERE id = 8")
    rows = conn.execute("SELECT balance, expense_id, income_id FROM fund_entry ORDER BY id")
    assert [tuple(row) for row in rows] == [(100, None, None), (200, None, None)]


def test_category_modification_backfills_from_discretionary_expenses(conn, tmp_path):
    # A database migrated before 0022 existed has only created_at to go
    # on, so each envelope's last modification per budget month starts as
    # its newest discretionary expense — by when the row was entered, not
    # its transaction date — numbered oldest to newest, a same-second tie
    # falling to the later row. Fund-funded and uncategorized lines never
    # moved an envelope bar, so they leave no row.
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if sql_file.name < "0022":
            (tmp_path / sql_file.name).write_text(sql_file.read_text())
    migrate(conn, tmp_path)
    conn.executemany(
        "INSERT INTO category (id, name) VALUES (?, ?)",
        [(1, "Groceries"), (2, "Gas"), (3, "Gifts"), (4, "Vices")],
    )
    conn.execute("INSERT INTO fund (id, name, kind) VALUES (1, 'Car', 'sinking')")
    conn.executemany(
        "INSERT INTO expense_line (id, txn_date, budget_month, category_id, amount,"
        " funded_from, fund_id, created_at) VALUES (?, ?, ?, ?, 1000, ?, ?, ?)",
        [
            (1, "2026-09-03", "2026-09", 1, "discretionary", None, "2026-09-03 10:00:00"),
            (2, "2026-09-10", "2026-09", 2, "discretionary", None, "2026-09-10 09:00:00"),
            # Backdated: entered on the 20th for the 1st.
            (3, "2026-09-01", "2026-09", 1, "discretionary", None, "2026-09-20 08:00:00"),
            (4, "2026-09-21", "2026-09", 3, "fund", 1, "2026-09-21 08:00:00"),
            (5, "2026-09-22", "2026-09", None, "discretionary", None, "2026-09-22 08:00:00"),
            (6, "2026-10-02", "2026-10", 1, "discretionary", None, "2026-10-02 12:00:00"),
            (7, "2026-10-02", "2026-10", 4, "discretionary", None, "2026-10-02 12:00:00"),
        ],
    )
    migration = "0022_category_modification.sql"
    (tmp_path / migration).write_text((MIGRATIONS_DIR / migration).read_text())
    assert migrate(conn, tmp_path) == [migration]
    rows = conn.execute(
        "SELECT category_id, budget_month, seq, modified_at FROM category_modification ORDER BY seq"
    ).fetchall()
    assert rows == [
        (2, "2026-09", 1, "2026-09-10 09:00:00"),
        (1, "2026-09", 2, "2026-09-20 08:00:00"),
        (1, "2026-10", 3, "2026-10-02 12:00:00"),
        (4, "2026-10", 4, "2026-10-02 12:00:00"),
    ]


def test_fund_details_leaves_existing_funds_without_any(conn, tmp_path):
    # A database migrated before 0025 existed holds funds that never had
    # hand-typed details. Nothing is backfilled: they read NULL, which
    # the API returns as no details at all.
    for sql_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if sql_file.name < "0025":
            (tmp_path / sql_file.name).write_text(sql_file.read_text())
    migrate(conn, tmp_path)
    conn.execute("INSERT INTO fund (name, kind) VALUES ('Front door', 'sinking')")
    migration = "0025_fund_details.sql"
    (tmp_path / migration).write_text((MIGRATIONS_DIR / migration).read_text())
    assert migrate(conn, tmp_path) == [migration]
    row = conn.execute("SELECT name, details FROM fund").fetchone()
    assert tuple(row) == ("Front door", None)
