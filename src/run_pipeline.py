from contextlib import closing
from datetime import datetime, timedelta, timezone

import pandas as pd

from extract import extract_all
from load import (
    connect,
    export_csv,
    last_dates,
    load_coins,
    read_joined,
    replace_table,
    upsert,
)
from transform import add_metrics, build_dates, clean_candles, clean_market
from update_forecasts import update_forecasts

FORECAST_DAYS = 7


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def quality_report(facts):
    rows = []
    for coin_id, group in facts.groupby("coin_id"):
        span = (group["date"].max() - group["date"].min()).days + 1
        compared = group.dropna(subset=["gecko_price"])
        gap = (compared["close"] / compared["gecko_price"] - 1).abs()
        rows.append({
            "coin_id": coin_id,
            "first_date": group["date"].min(),
            "last_date": group["date"].max(),
            "row_count": len(group),
            "missing_days": span - len(group),
            "duplicate_days": int(group["date"].duplicated().sum()),
            "invalid_prices": int(((group["low"] <= 0) | (group["high"] < group["low"])
                                   | (group["close"] > group["high"]) | (group["close"] < group["low"])).sum()),
            "market_cap_days": int(group["market_cap"].notna().sum()),
            "median_source_gap": gap.median(),
            "max_source_gap": gap.max(),
        })
    return pd.DataFrame(rows)


def check_quality(quality):
    if quality["duplicate_days"].sum() or quality["invalid_prices"].sum():
        raise ValueError("Data quality check failed: duplicate days or invalid prices found")
    behind = quality.loc[quality["last_date"] < quality["last_date"].max(), "coin_id"]
    if len(behind):
        raise ValueError(f"Data quality check failed: no price for the latest day for {', '.join(behind)}")


def refresh(connection):
    today = datetime.now(timezone.utc).date()
    candles, markets = extract_all(last_dates(connection, "stg_price"), last_dates(connection, "stg_market"))
    prices = pd.concat([clean_candles(c, rows, today) for c, rows in candles.items()])
    market = pd.concat([clean_market(c, payload, today) for c, payload in markets.items()])
    load_coins(connection)
    upsert(connection, "stg_price", prices, ["coin_id", "date"])
    upsert(connection, "stg_market", market, ["coin_id", "date"])

    facts = add_metrics(read_joined(connection))
    dates = build_dates(facts["date"].min(), facts["date"].max() + timedelta(days=FORECAST_DAYS))
    quality = quality_report(facts)
    check_quality(quality)
    forecasts = update_forecasts(facts)

    tables = {"fact_market_daily": facts, "dim_date": dates, "data_quality": quality, **forecasts}
    for name, table in tables.items():
        replace_table(connection, name, table)
        export_csv(name, table)
    export_csv("dim_coin", pd.read_sql("SELECT coin_id, symbol, coin_name FROM dim_coin", connection))
    return len(prices), len(market), facts, quality, forecasts


def main():
    with closing(connect()) as connection:
        with connection:
            run_id = connection.execute(
                "INSERT INTO etl_run_log (started_at, status) VALUES (?, 'running')", (utc_now(),)).lastrowid
        status, message, counts, latest = "success", "", (None, None), None
        try:
            price_rows, market_rows, facts, quality, forecasts = refresh(connection)
            counts, latest = (price_rows, market_rows), facts["date"].max().strftime("%Y-%m-%d")
            print(quality.to_string(index=False))
            print(f"Fact rows: {len(facts)}, latest day: {latest}")
            if forecasts:
                print(f"Forecast rows: {sum(len(table) for table in forecasts.values())}")
            else:
                message = "No saved model found, forecasts not updated"
                print(message)
        except Exception as error:
            status, message = "failed", f"{type(error).__name__}: {error}"[:500]
            raise
        finally:
            with connection:
                connection.execute(
                    "UPDATE etl_run_log SET finished_at = ?, status = ?, price_rows = ?, market_rows = ?, "
                    "latest_date = ?, message = ? WHERE run_id = ?",
                    (utc_now(), status, *counts, latest, message, run_id))
            export_csv("etl_run_log", pd.read_sql("SELECT * FROM etl_run_log", connection))


if __name__ == "__main__":
    main()
