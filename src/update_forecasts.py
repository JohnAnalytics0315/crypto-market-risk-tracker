import numpy as np
import pandas as pd
import torch

from config import MODEL_DIR
from forecasting import (
    FEATURES,
    HORIZON,
    STEPS,
    TARGETS,
    SequenceNetwork,
    build_features,
    make_windows,
    predict,
)

MODEL_PATH = MODEL_DIR / "forecast_model.pt"
VALIDATION_DAYS = 365
ANNUAL = np.sqrt(365)
NAIVE_VOLATILITY = {"Last 7 days": "range_7d", "Last 30 days": None}


def days(count):
    return pd.Timedelta(count, "D")


def load_model(path=MODEL_PATH):
    saved = torch.load(path, weights_only=True)
    networks = []
    for state in saved["states"]:
        network = SequenceNetwork(saved["params"]["cell"], saved["params"]["hidden"], saved["params"]["dropout"])
        network.load_state_dict(state)
        networks.append(network)
    return saved, networks


def forecast_tables(facts, saved, networks):
    frame = build_features(facts)
    mean, std = (pd.Series(saved[name])[FEATURES] for name in ("feature_mean", "feature_std"))
    windows, ends = make_windows(frame, saved["params"]["window"], mean, std)
    rows = frame.iloc[ends].reset_index(drop=True)

    test_start = pd.Timestamp(saved["trained_through"]) + days(HORIZON + 1 + VALIDATION_DAYS)
    live = rows["date"] == frame["date"].max()
    tested = rows[TARGETS].notna().all(axis=1) & (rows["date"] >= test_start)
    chosen = np.concatenate([np.flatnonzero(tested), np.flatnonzero(live)])
    rows, kind = rows.iloc[chosen].reset_index(drop=True), np.where(live.iloc[chosen], "Live", "Test")

    naive = np.zeros((len(rows), len(TARGETS)))
    if NAIVE_VOLATILITY[saved["best_naive"]]:
        naive[:, -1] = rows[NAIVE_VOLATILITY[saved["best_naive"]]]
    predictions = {
        "Naive": naive,
        "Network": predict(networks, windows[chosen]) * np.array(saved["target_scale"], dtype=np.float32),
    }

    close = rows["close"].to_numpy()[:, None]
    scale = rows["sigma"].to_numpy()[:, None] * STEPS
    price = predictions[saved["selected"]["Price"]][:, :HORIZON]
    width, width_90 = np.array(saved["interval_width"]), np.array(saved["interval_width_90"])
    bands = {
        "price_forecast": close * np.exp(price * scale),
        "low_80": close * np.exp((price - width) * scale),
        "high_80": close * np.exp((price + width) * scale),
        "low_90": close * np.exp((price - width_90) * scale),
        "high_90": close * np.exp((price + width_90) * scale),
        "network_price": close * np.exp(predictions["Network"][:, :HORIZON] * scale),
        "naive_price": np.repeat(close, HORIZON, axis=1),
        "actual_price": close * np.exp(rows[TARGETS[:HORIZON]].to_numpy() * scale),
    }

    base = rows[["coin_id", "date"]].rename(columns={"date": "origin_date"}).assign(kind=kind)
    parts = []
    for h in range(1, HORIZON + 1):
        part = base.assign(forecast_date=base["origin_date"] + days(h), horizon=h, model=saved["selected"]["Price"])
        for column, values in bands.items():
            part[column] = values[:, h - 1]
        parts.append(part)
    price_forecast = pd.concat(parts).sort_values(["coin_id", "origin_date", "horizon"]).reset_index(drop=True)

    level = rows["range_30"].to_numpy() * ANNUAL
    volatility = {name: np.exp(values[:, -1]) * level for name, values in predictions.items()}
    volatility_forecast = base.assign(
        model=saved["selected"]["Volatility"],
        volatility_forecast=volatility[saved["selected"]["Volatility"]],
        network_volatility=volatility["Network"],
        naive_volatility=volatility["Naive"],
        actual_volatility=rows["future_range"].to_numpy() * ANNUAL,
    ).sort_values(["coin_id", "origin_date"]).reset_index(drop=True)
    return {"fact_price_forecast": price_forecast, "fact_volatility_forecast": volatility_forecast}


def update_forecasts(facts):
    if not MODEL_PATH.exists():
        return {}
    return forecast_tables(facts, *load_model())
