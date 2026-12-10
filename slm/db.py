"""Postgres access (psycopg 3). Schema lives in db/schema.sql."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from contextlib import contextmanager

import pandas as pd
import psycopg

from slm.config import ROOT, get_settings

SCHEMA = ROOT / "db" / "schema.sql"


def connect() -> psycopg.Connection:
    return psycopg.connect(get_settings().database_url)


@contextmanager
def cursor():
    with connect() as conn, conn.cursor() as cur:
        yield cur


def check_connection() -> bool:
    with cursor() as cur:
        cur.execute("select 1")
        return cur.fetchone()[0] == 1


def init_schema() -> None:
    with connect() as conn:
        conn.execute(SCHEMA.read_text())


def insert_rows(table: str, cols: Sequence[str], rows: Iterable[Sequence]) -> int:
    rows = list(rows)
    if not rows:
        return 0
    placeholders = ",".join(["%s"] * len(cols))
    sql = f"insert into {table} ({','.join(cols)}) values ({placeholders}) on conflict do nothing"
    with connect() as conn, conn.cursor() as cur:
        cur.executemany(sql, rows)
    return len(rows)


def query_df(sql: str, params: Sequence | dict | None = None) -> pd.DataFrame:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


if __name__ == "__main__":
    print("database ok" if check_connection() else "database check failed")
