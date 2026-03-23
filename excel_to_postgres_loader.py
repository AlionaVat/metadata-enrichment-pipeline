#!/usr/bin/env python3

import argparse
import re
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.types import Text

TOKENS_UNKNOWN = {"", "unknown", "nan", "<na>", "none", "-", "n/a", "na", "?"}
IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def die(msg, code=1):
    print(f"ERROR: {msg}", file=sys.stderr)
    raise SystemExit(code)


def qident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def validate_ident(name: str, label: str):
    if not IDENT_RE.match(name):
        die(f"Invalid {label}: {name}")


def parse_sheet(v: str):
    if re.fullmatch(r"-?\d+", v):
        return int(v)
    return v


def main():
    ap = argparse.ArgumentParser(description="Load Excel data into PostgreSQL")
    ap.add_argument("--excel", required=True, help="Path to Excel file")
    ap.add_argument(
        "--conn",
        required=True,
        help="SQLAlchemy URL, e.g. postgresql+psycopg2://user:<PASSWORD>@localhost:5432/database",
    )
    ap.add_argument("--table", default="tracks")
    ap.add_argument("--schema", default=None)
    ap.add_argument("--sheet", type=parse_sheet, default=0)
    ap.add_argument("--chunksize", type=int, default=2000)
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--keep-unknown-tokens", action="store_true")
    ap.add_argument("--expected-composers", type=int, default=None)
    ap.add_argument("--strict-expected", action="store_true")
    args = ap.parse_args()

    xlsx = Path(args.excel)
    if not xlsx.exists():
        die(f"Excel not found: {xlsx}")

    if args.chunksize <= 0:
        die("--chunksize must be > 0")

    validate_ident(args.table, "table")
    if args.schema:
        validate_ident(args.schema, "schema")

    try:
        df = pd.read_excel(xlsx, sheet_name=args.sheet)
    except Exception as e:
        die(f"Failed to read Excel: {e}")

    df.columns = [str(c).strip() for c in df.columns]

    komponist_col = next((c for c in df.columns if c.casefold() == "komponist"), None)
    if not komponist_col:
        die(f"Column 'Komponist' not found. Columns: {df.columns.tolist()}")

    k = df[komponist_col].astype("string").fillna("").str.strip()
    is_unknown = k.str.lower().isin(TOKENS_UNKNOWN)

    total = int(len(df))
    valid = int((~is_unknown).sum())
    unknown = int(is_unknown.sum())

    print(f"Rows in Excel: {total}")
    print(f"Valid Komponist in Excel: {valid}")
    print(f"Empty/unknown in Excel: {unknown}")

    if not args.keep_unknown_tokens:
        df[komponist_col] = k.mask(is_unknown, pd.NA)
    else:
        df[komponist_col] = k

    for c in df.columns:
        s = df[c].astype("string")
        df[c] = s.where(s.notna(), None)

    engine = create_engine(args.conn)
    mode = "replace" if args.replace else "append"
    dtype_map = {c: Text() for c in df.columns}

    df.to_sql(
        args.table,
        engine,
        schema=args.schema,
        if_exists=mode,
        index=False,
        dtype=dtype_map,
        method="multi",
        chunksize=args.chunksize,
    )

    table_sql = qident(args.table)
    if args.schema:
        table_sql = f"{qident(args.schema)}.{table_sql}"
    col_sql = qident(komponist_col)

    db_sql = f"""
    WITH flags AS (
        SELECT
            CASE
                WHEN {col_sql} IS NULL
                  OR btrim({col_sql}) = ''
                  OR lower(btrim({col_sql})) IN ('unknown','nan','<na>','none','-','n/a','na','?')
                THEN 1 ELSE 0
            END AS is_unknown
        FROM {table_sql}
    )
    SELECT
        COUNT(*)::bigint AS total,
        SUM(is_unknown)::bigint AS empty_or_unknown,
        (COUNT(*) - SUM(is_unknown))::bigint AS valid_komponist
    FROM flags;
    """

    with engine.begin() as conn:
        row = conn.execute(text(db_sql)).mappings().first()
        db_total = int(row["total"])
        db_unknown = int(row["empty_or_unknown"])
        db_valid = int(row["valid_komponist"])

    print(
        {
            "total": db_total,
            "empty_or_unknown": db_unknown,
            "valid_komponist": db_valid,
        }
    )

    if args.expected_composers is not None and db_valid != args.expected_composers:
        msg = (
            f"Expected composers mismatch: "
            f"expected={args.expected_composers}, got={db_valid}"
        )
        if args.strict_expected:
            die(msg, code=2)
        print("WARNING:", msg)

    print("Done.")


if __name__ == "__main__":
    main()
