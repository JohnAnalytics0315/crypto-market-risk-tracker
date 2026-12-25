import os
import sqlite3
from contextlib import closing

import pandas as pd

from config import COINS, DB_PATH, EXPORT_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS dim_coin (
    coin_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, coin_name TEXT NOT NULL, pair TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stg_price (
    coin_id TEXT NOT NULL, date TEXT NOT NULL, open REAL, high REAL, low REAL, close REAL,
    volume_coin REAL, volume_usd REAL, PRIMARY KEY (coin_id, date));
CREATE TABLE IF NOT EXISTS stg_market (
    coin_id TEXT NOT NULL, date TEXT NOT NULL, gecko_price REAL, market_cap REAL,
    market_volume_usd REAL, PRIMARY KEY (coin_id, date));
CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT NOT NULL, finished_at TEXT,
    status TEXT NOT NULL, price_rows INTEGER, market_rows INTEGER, latest_date TEXT, message TEXT);
"""


def connect(path=DB_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.executescript(SCHEMA)
    return connection


def upsert(connection, table, frame, keys):
    data = frame.copy()
    if "date" in data:
        data["date"] = pd.to_datetime(data["date"]).dt.strftime("%Y-%m-%d")
    data = data.astype(object).where(data.notna(), None)
    columns = list(data.columns)
    updates = ", ".join(f"{c} = excluded.{c}" for c in columns if c not in keys)
    sql = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))}) "
           f"ON CONFLICT ({', '.join(keys)}) DO UPDATE SET {updates}")
    with connection:
        connection.executemany(sql, data.itertuples(index=False, name=None))


def load_coins(connection):
    upsert(connection, "dim_coin", pd.DataFrame(COINS), ["coin_id"])


def last_dates(connection, table):
    return dict(connection.execute(f"SELECT coin_id, MAX(date) FROM {table} GROUP BY coin_id"))


def read_joined(connection):
    query = """
        SELECT p.*, m.gecko_price, m.market_cap, m.market_volume_usd
        FROM stg_price p LEFT JOIN stg_market m ON m.coin_id = p.coin_id AND m.date = p.date
        ORDER BY p.coin_id, p.date"""
    return pd.read_sql(query, connection, parse_dates=["date"])


def replace_table(connection, table, frame):
    data = frame.copy()
    for column in data.select_dtypes("datetime").columns:
        data[column] = data[column].dt.strftime("%Y-%m-%d")
    with connection:
        data.to_sql(table, connection, if_exists="replace", index=False)


def export_csv(name, frame, folder=EXPORT_DIR):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.csv"
    temporary = target.with_suffix(".tmp")
    frame.to_csv(temporary, index=False, date_format="%Y-%m-%d", encoding="utf-8")
    os.replace(temporary, target)


def read_table(table, path=DB_PATH, dates=("date",)):
    with closing(connect(path)) as connection:
        return pd.read_sql(f"SELECT * FROM {table}", connection, parse_dates=list(dates))
