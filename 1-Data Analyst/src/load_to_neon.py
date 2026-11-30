"""
load_to_neon.py — Load the raw CSVs into a Neon PostgreSQL database (instructor step).

Usage:
    export DATABASE_URL="postgresql://user:password@host/dbname?sslmode=require"
    python src/load_to_neon.py                 # creates schema laurier_raw and loads all 7 tables
    python src/load_to_neon.py --tables orders reviews   # reload only some tables

Loads with COPY (fast, ~1 minute on the free tier). Rows are loaded AS-IS,
duplicates and traps included — that is the point of the exercise.
"""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path

import pandas as pd
import psycopg

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
TABLES = ["customers", "sellers", "products", "orders", "order_items", "payments", "reviews"]


def copy_table(conn: psycopg.Connection, table: str) -> int:
    df = pd.read_csv(RAW / f"{table}.csv")
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False, na_rep="")
    buf.seek(0)
    cols = ", ".join(df.columns)
    with conn.cursor() as cur:
        cur.execute(f"TRUNCATE laurier_raw.{table}")
        with cur.copy(f"COPY laurier_raw.{table} ({cols}) FROM STDIN WITH (FORMAT csv, NULL '')") as cp:
            while chunk := buf.read(1 << 20):
                cp.write(chunk)
    conn.commit()
    return len(df)


def main(tables: list[str]) -> None:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL (Neon connection string with ?sslmode=require)")
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
        conn.commit()
        for t in tables:
            n = copy_table(conn, t)
            print(f"loaded laurier_raw.{t}: {n:,} rows")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables", nargs="*", default=TABLES)
    main(ap.parse_args().tables)
