import numpy as np
import pandas as pd

ANNUAL_DAYS = 365
DAY_MS = 86_400_000


def clean_candles(coin_id, rows, today):
    frame = pd.DataFrame([row[:8] for row in rows], columns=[
        "open_time", "open", "high", "low", "close", "volume_coin", "close_time", "volume_usd"])
    frame["date"] = pd.to_datetime(frame["open_time"], unit="ms").dt.normalize()
    prices = ["open", "high", "low", "close", "volume_coin", "volume_usd"]
    frame[prices] = frame[prices].astype(float)
    frame = frame[frame["date"] < pd.Timestamp(today)]
    frame = frame.drop_duplicates("date", keep="last").sort_values("date")
    frame.insert(0, "coin_id", coin_id)
    return frame[["coin_id", "date"] + prices].reset_index(drop=True)


def clean_market(coin_id, payload, today):
    names = {"prices": "gecko_price", "market_caps": "market_cap", "total_volumes": "market_volume_usd"}
    parts = []
    for key, name in names.items():
        part = pd.DataFrame(payload[key], columns=["timestamp", name])
        part = part[part["timestamp"] % DAY_MS == 0]
        parts.append(part.drop_duplicates("timestamp", keep="last").set_index("timestamp"))
    frame = pd.concat(parts, axis=1).reset_index()
    frame["date"] = pd.to_datetime(frame["timestamp"] - DAY_MS, unit="ms").dt.normalize()
    frame = frame[frame["date"] < pd.Timestamp(today)].sort_values("date")
    frame["market_cap"] = frame["market_cap"].where(frame["market_cap"] > 0)
    frame.insert(0, "coin_id", coin_id)
    return frame[["coin_id", "date", "gecko_price", "market_cap", "market_volume_usd"]].reset_index(drop=True)


def add_metrics(prices):
    frame = prices.sort_values(["coin_id", "date"]).reset_index(drop=True)
    groups = frame.groupby("coin_id", sort=False)
    days_since = groups["date"].diff().dt.days
    previous = groups["close"].shift(1).where(days_since == 1)
    frame["daily_return"] = frame["close"] / previous - 1
    frame["log_return"] = np.log(frame["close"] / previous)
    frame["ma_7"] = groups["close"].transform(lambda s: s.rolling(7).mean())
    frame["ma_30"] = groups["close"].transform(lambda s: s.rolling(30).mean())
    frame["volatility_30d"] = frame.groupby("coin_id", sort=False)["log_return"].transform(
        lambda s: s.rolling(30, min_periods=25).std()) * np.sqrt(ANNUAL_DAYS)
    frame["range_variance"] = np.log(frame["high"] / frame["low"]) ** 2 / (4 * np.log(2))
    frame["peak_price"] = groups["high"].cummax()
    frame["drawdown"] = frame["close"] / frame["peak_price"] - 1
    return frame


def build_dates(first, last):
    dates = pd.DataFrame({"date": pd.date_range(first, last, freq="D")})
    day = dates["date"].dt
    dates["year"] = day.year
    dates["quarter"] = "Q" + day.quarter.astype(str)
    dates["month_number"] = day.month
    dates["month_name"] = day.strftime("%b")
    dates["year_month"] = day.strftime("%Y-%m")
    dates["week_start"] = dates["date"] - pd.to_timedelta(day.weekday, unit="D")
    dates["weekday_number"] = day.weekday + 1
    dates["weekday_name"] = day.strftime("%a")
    return dates
