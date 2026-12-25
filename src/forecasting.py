import numpy as np
import pandas as pd
import torch
from torch import nn

HORIZON = 7
FEATURES = [
    "return_scaled", "range_1d", "range_7d", "range_level", "volume_relative", "trend",
    "btc_return", "btc_range", "drawdown", "weekday_sin", "weekday_cos",
]
RETURN_TARGETS = [f"return_{h}" for h in range(1, HORIZON + 1)]
TARGETS = RETURN_TARGETS + ["volatility"]
STEPS = np.sqrt(np.arange(1, HORIZON + 1))


def coin_features(group):
    frame = group.sort_values("date").copy()
    log_close = np.log(frame["close"])
    variance = frame["range_variance"].clip(lower=1e-8)
    frame["sigma"] = frame["log_return"].rolling(30).std().clip(lower=1e-4)
    frame["range_30"] = np.sqrt(variance.rolling(30).mean())
    frame["range_7"] = np.sqrt(variance.rolling(7).mean())
    frame["return_scaled"] = (frame["log_return"] / frame["sigma"]).clip(-6, 6)
    frame["range_1d"] = np.log(np.sqrt(variance) / frame["range_30"]).clip(-4, 4)
    frame["range_7d"] = np.log(frame["range_7"] / frame["range_30"])
    frame["range_level"] = np.log(frame["range_30"])
    volume = frame["volume_usd"].clip(lower=1)
    frame["volume_relative"] = np.log(volume / volume.rolling(30).mean()).clip(-4, 4)
    frame["trend"] = (np.log(frame["ma_7"] / frame["ma_30"]) / frame["sigma"]).clip(-10, 10)
    angle = 2 * np.pi * frame["date"].dt.weekday / 7
    frame["weekday_sin"], frame["weekday_cos"] = np.sin(angle), np.cos(angle)
    for h in range(1, HORIZON + 1):
        future = log_close.shift(-h) - log_close
        frame[f"return_{h}"] = future / (frame["sigma"] * np.sqrt(h))
    frame["future_range"] = np.sqrt(variance.rolling(HORIZON).mean().shift(-HORIZON))
    frame["volatility"] = np.log(frame["future_range"] / frame["range_30"])
    return frame


def build_features(facts):
    frame = pd.concat([coin_features(g) for _, g in facts.groupby("coin_id")], ignore_index=True)
    bitcoin = frame.loc[frame["coin_id"] == "bitcoin", ["date", "return_scaled", "range_1d"]]
    bitcoin = bitcoin.rename(columns={"return_scaled": "btc_return", "range_1d": "btc_range"})
    return frame.merge(bitcoin, on="date", how="left").sort_values(["coin_id", "date"]).reset_index(drop=True)


def make_windows(frame, window, mean, std):
    values = ((frame[FEATURES] - mean) / std).to_numpy(dtype=np.float32)
    valid = np.isfinite(values).all(axis=1)
    coins = frame["coin_id"].to_numpy()
    days = frame["date"].to_numpy().astype("datetime64[D]").astype(int)
    ends = np.arange(window - 1, len(frame))
    starts = ends - window + 1
    count = np.concatenate([[0], np.cumsum(valid)])
    usable = ((coins[starts] == coins[ends]) & (days[ends] - days[starts] == window - 1)
              & (count[ends + 1] - count[starts] == window))
    ends = ends[usable]
    windows = values[ends[:, None] + np.arange(-window + 1, 1)]
    return windows, ends


class SequenceNetwork(nn.Module):
    def __init__(self, cell, hidden, dropout, inputs=len(FEATURES), outputs=len(TARGETS)):
        super().__init__()
        self.recurrent = {"GRU": nn.GRU, "LSTM": nn.LSTM}[cell](inputs, hidden, batch_first=True)
        self.dropout = nn.Dropout(dropout)
        self.output = nn.Linear(hidden, outputs)

    def forward(self, batch):
        sequence, _ = self.recurrent(batch)
        return self.output(self.dropout(sequence[:, -1]))


def predict(networks, windows, batch=4096):
    outputs = []
    with torch.no_grad():
        for network in networks:
            network.eval()
            parts = [network(torch.from_numpy(windows[i:i + batch])) for i in range(0, len(windows), batch)]
            outputs.append(torch.cat(parts).numpy())
    return np.mean(outputs, axis=0)
