import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

from config import (
    BINANCE_URL,
    COINGECKO_MAX_DAYS,
    COINGECKO_URL,
    COINS,
    HISTORY_START,
    OVERLAP_DAYS,
    RAW_DIR,
)

RETRY_STATUS = {429, 500, 502, 503, 504}


def get_json(url, params, attempts=6):
    for attempt in range(attempts):
        try:
            response = requests.get(url, params=params, timeout=30)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == attempts - 1:
                raise
            time.sleep(min(60, 5 * 2**attempt))
            continue
        if response.status_code in RETRY_STATUS and attempt < attempts - 1:
            retry_after = response.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else 5 * 2**attempt
            time.sleep(min(90, max(wait, 5)))
            continue
        response.raise_for_status()
        return response.json()


def save_raw(name, payload):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / name).write_text(json.dumps(payload), encoding="utf-8")


def to_ms(date_text):
    return int(datetime.fromisoformat(date_text).replace(tzinfo=timezone.utc).timestamp() * 1000)


def fetch_binance(coin, last_date, stamp):
    start = HISTORY_START
    if last_date:
        start = (datetime.fromisoformat(last_date) - timedelta(days=OVERLAP_DAYS)).date().isoformat()
    cursor, rows = to_ms(start), []
    while True:
        params = {"symbol": coin["pair"], "interval": "1d", "startTime": cursor, "limit": 1000}
        page = get_json(f"{BINANCE_URL}/klines", params)
        rows.extend(page)
        if len(page) < 1000:
            break
        cursor = page[-1][0] + 1
    save_raw(f"binance_{coin['symbol']}_{stamp}.json", rows)
    return coin["coin_id"], rows


def fetch_coingecko(coin, last_cap_date, stamp):
    days = COINGECKO_MAX_DAYS
    if last_cap_date:
        age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(last_cap_date).date()).days
        days = min(COINGECKO_MAX_DAYS, age + OVERLAP_DAYS)
    params = {"vs_currency": "usd", "days": days, "interval": "daily"}
    payload = get_json(f"{COINGECKO_URL}/coins/{coin['coin_id']}/market_chart", params)
    save_raw(f"coingecko_{coin['symbol']}_{stamp}.json", payload)
    return coin["coin_id"], payload


def fetch_coingecko_all(last_cap_dates, stamp, pause=5):
    results = {}
    for position, coin in enumerate(COINS):
        if position:
            time.sleep(pause)
        coin_id, payload = fetch_coingecko(coin, last_cap_dates.get(coin["coin_id"]), stamp)
        results[coin_id] = payload
    return results


def extract_all(last_dates, last_cap_dates):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with ThreadPoolExecutor(max_workers=5) as pool:
        gecko_job = pool.submit(fetch_coingecko_all, last_cap_dates, stamp)
        candle_jobs = [
            pool.submit(fetch_binance, coin, last_dates.get(coin["coin_id"]), stamp) for coin in COINS
        ]
        candles = dict(job.result() for job in candle_jobs)
        return candles, gecko_job.result()
