"""
Build a plain-English + SQL description of gold tables for the AI chat.

What this does:
  Reads column names and types from the DuckDB warehouse (gold schema only)
  and turns them into text the language model can use when writing SQL.

Why:
  The AI must only know about reporting tables (fact + dims), not raw MySQL
  or bronze/silver. That keeps answers aligned with Power BI.

How to try it (venv on, from the project folder):
  python -m text2sql.schema
"""

from __future__ import annotations

import os
from pathlib import Path

import duckdb
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DUCKDB_PATH = ROOT / os.environ.get("DUCKDB_PATH", "duckdb_warehouse/warehouse.duckdb")
GOLD_SCHEMA = "main_gold"

# Only these tables are allowed for text-to-SQL
GOLD_TABLES = [
    "fact_sales",
    "dim_date",
    "dim_location",
    "dim_product",
    "dim_staff",
    "dim_customer",
]

# Short business notes so the AI picks the right columns
TABLE_NOTES = {
    "fact_sales": (
        "One row = one sale or return LINE (not one receipt). "
        "Join dims on date_key, location_key, product_key, staff_key, customer_key. "
        "staff_key null for online; customer_key null for guests. "
        "Money: revenue_inc_gst / revenue_ex_gst (signed; returns negative — do not subtract returns twice). "
        "discount_inc_gst, gst_amount, product_cost_ex_gst. "
        "channel is 'offline' (in-store) or 'online'. is_return true for returns. "
        "Trading date = date_key (local business day), not pipeline run time."
    ),
    "dim_date": (
        "Calendar / trading day. PK date_key (YYYYMMDD). "
        "Use full_date, calendar_year, calendar_month, fiscal_year_au, season_au."
    ),
    "dim_location": (
        "Store or online location. PK location_key. "
        "Use store_name, store_code, state_code, channel."
    ),
    "dim_product": (
        "Product VERSION (source-managed SCD2 in OLTP). PK product_key = product version. "
        "fact_sales.product_key is the version stamped on the ticket (not re-picked by sale date). "
        "category_name = Category at that version. "
        "Use product_name, category_name, brand_name, sku."
    ),
    "dim_staff": (
        "Staff VERSION (source-managed SCD2 in OLTP). PK staff_key = staff version. "
        "fact_sales.staff_key is the version stamped on the ticket. "
        "Use role_name and staff_key / staff_id for attribution. "
        "Names and email are not in gold. Online sales may have no staff."
    ),
    "dim_customer": (
        "Customer VERSION (warehouse SCD2 from dbt snapshot). PK customer_key is a version id. "
        "fact_sales.customer_key is the version valid on the sale trading date "
        "(state_code/address as-at that day). Also has durable customer_id, valid_from, "
        "valid_to, is_current. Guests are null on the fact. "
        "Names, email, and phone are not in gold — use state_code / suburb / postcode only."
    ),
}

# Shared metric rules for the model (keep aligned with docs/data-understanding.md §5)
BUSINESS_RULES = """
Business rules for SQL (must follow):
- Grain: count or sum fact_sales lines carefully; three lines on one receipt are three rows, not three purchases.
- Default money for "revenue" / "sales $" unless the user specifies GST: use revenue_ex_gst.
If they say including GST / inc GST, use revenue_inc_gst.
- Returns: is_return = true; amounts are signed — SUM already nets returns. Never subtract returns again.
- Channel: use fact_sales.channel ('offline' or 'online'). offline = in-store.
- Category: join dim_product on product_key; use category_name (category at time of sale / product version).
- Trading date filters: join dim_date on date_key (or filter date_key); not an import/load timestamp.
- There is no imported_at / loaded_at column on gold.
- Ambiguous "sales": prefer revenue_ex_gst by trading date; if unclear, prefer that default over inventing metrics.
""".strip()


def connect() -> duckdb.DuckDBPyConnection:
    if not DUCKDB_PATH.exists():
        raise FileNotFoundError(
            f"Warehouse not found: {DUCKDB_PATH}. Run the pipeline first."
        )
    return duckdb.connect(str(DUCKDB_PATH), read_only=True)


def list_gold_columns(con: duckdb.DuckDBPyConnection, table: str) -> list[tuple[str, str]]:
    rows = con.execute(
        """
        select column_name, data_type
        from information_schema.columns
        where table_schema = ?
          and table_name = ?
        order by ordinal_position
        """,
        [GOLD_SCHEMA, table],
    ).fetchall()
    return [(name, dtype) for name, dtype in rows]


def build_schema_prompt(con: duckdb.DuckDBPyConnection | None = None) -> str:
    """Return text describing gold tables for the LLM prompt."""
    own_con = con is None
    if own_con:
        con = connect()

    parts = [
        "You are helping with Australian retail sales reporting.",
        "Write DuckDB SQL only. Use ONLY these tables in schema main_gold "
        f"({', '.join(GOLD_TABLES)}).",
        "Qualify tables as main_gold.<table>. Prefer joins from fact_sales to dimensions.",
        "Do not invent tables or columns. Do not query bronze, silver, raw, or information_schema.",
        "Do not use read_csv / read_text / file functions. Do not touch .env or secrets.",
        "Do not run DDL or change data (no INSERT/UPDATE/DELETE/DROP/ALTER/COPY).",
        "",
        BUSINESS_RULES,
        "",
    ]

    try:
        for table in GOLD_TABLES:
            fq = f"{GOLD_SCHEMA}.{table}"
            cols = list_gold_columns(con, table)
            if not cols:
                raise RuntimeError(f"Missing gold table: {fq}")

            parts.append(f"TABLE {fq}")
            parts.append(f"  Note: {TABLE_NOTES[table]}")
            parts.append("  Columns:")
            for name, dtype in cols:
                parts.append(f"    - {name} ({dtype})")
            parts.append("")
    finally:
        if own_con and con is not None:
            con.close()

    return "\n".join(parts).strip() + "\n"


def main() -> None:
    text = build_schema_prompt()
    print(text)
    print("---")
    print(f"Schema characters: {len(text)}")
    print("OK: gold schema context ready for the AI step.")


if __name__ == "__main__":
    main()
