import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from load import connect, upsert
from run_pipeline import check_quality, quality_report
from transform import DAY_MS, add_metrics, clean_candles, clean_market
from update_forecasts import MODEL_PATH, update_forecasts


def ms(text):
    return int(pd.Timestamp(text).timestamp() * 1000)


def candle(day, close):
    return [ms(day), "1", "5", "0.5", str(close), "10", ms(day) + DAY_MS - 1, "20", 3]


def price_frame(closes, start="2024-01-01"):
    closes = np.asarray(closes, dtype=float)
    return pd.DataFrame({
        "coin_id": "x", "date": pd.date_range(start, periods=len(closes)), "open": closes,
        "high": closes * 1.01, "low": closes * 0.99, "close": closes})


class TransformTests(unittest.TestCase):
    def test_candles_drop_duplicates_and_open_day(self):
        rows = [candle("2024-01-01", 1), candle("2024-01-02", 2), candle("2024-01-02", 3), candle("2024-01-03", 4)]
        frame = clean_candles("x", rows, date(2024, 1, 3))
        self.assertEqual(frame["date"].dt.day.tolist(), [1, 2])
        self.assertEqual(frame["close"].tolist(), [1.0, 3.0])

    def test_midnight_market_value_belongs_to_previous_day(self):
        points = [[ms("2024-01-02"), 10.0], [ms("2024-01-03"), 11.0], [ms("2024-01-03 09:30"), 12.0]]
        payload = {"prices": points, "market_caps": points, "total_volumes": points}
        frame = clean_market("x", payload, date(2024, 1, 3))
        self.assertEqual(frame["date"].dt.day.tolist(), [1, 2])
        self.assertEqual(frame["gecko_price"].tolist(), [10.0, 11.0])

    def test_returns_and_drawdown(self):
        frame = add_metrics(price_frame([100, 110, 55]))
        self.assertAlmostEqual(frame["daily_return"][1], 0.10)
        self.assertAlmostEqual(frame["drawdown"][2], 55 / (110 * 1.01) - 1)

    def test_return_is_blank_after_a_missing_day(self):
        frame = add_metrics(price_frame([100, 110, 120]).drop(index=1))
        self.assertTrue(frame["daily_return"].isna().all())

    def test_metrics_do_not_use_future_values(self):
        closes = np.exp(np.random.default_rng(1).normal(0, 0.03, 80).cumsum())
        full = add_metrics(price_frame(closes)).iloc[:60]
        early = add_metrics(price_frame(closes[:60]))
        pd.testing.assert_frame_equal(full, early)


class LoadTests(unittest.TestCase):
    def test_upsert_twice_keeps_row_count_and_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            with closing(connect(Path(folder) / "t.db")) as connection:
                frame = pd.DataFrame({"coin_id": ["x", "x"], "date": ["2024-01-01", "2024-01-02"], "close": [1.0, 2.0]})
                upsert(connection, "stg_price", frame, ["coin_id", "date"])
                upsert(connection, "stg_price", frame.assign(close=[1.0, 9.0]), ["coin_id", "date"])
                rows = connection.execute("SELECT close FROM stg_price ORDER BY date").fetchall()
        self.assertEqual(rows, [(1.0,), (9.0,)])


class QualityTests(unittest.TestCase):
    def report(self, last_days):
        parts = [price_frame([1.0] * n).assign(coin_id=str(i), gecko_price=1.0, market_cap=1.0) for i, n in enumerate(last_days)]
        return quality_report(pd.concat(parts))

    def test_complete_data_passes(self):
        check_quality(self.report([5, 5]))

    def test_coin_without_the_latest_day_fails(self):
        with self.assertRaisesRegex(ValueError, "latest day for 1"):
            check_quality(self.report([5, 4]))


@unittest.skipUnless(MODEL_PATH.exists(), "no saved model")
class ForecastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        generator = np.random.default_rng(3)
        parts = []
        for coin_id in ("bitcoin", "x"):
            closes = 100 * np.exp(generator.normal(0, 0.03, 200).cumsum())
            parts.append(price_frame(closes, "2025-09-01").assign(
                coin_id=coin_id, high=closes * (1 + generator.uniform(0.005, 0.05, 200)),
                volume_usd=generator.uniform(1e6, 2e6, 200)))
        cls.facts = add_metrics(pd.concat(parts))
        cls.last_day = cls.facts["date"].max()
        cls.tables = update_forecasts(cls.facts)

    def test_each_coin_gets_seven_live_days(self):
        price = self.tables["fact_price_forecast"]
        live = price[price["kind"] == "Live"]
        self.assertEqual(live.groupby("coin_id")["horizon"].apply(list).tolist(), [list(range(1, 8))] * 2)
        self.assertTrue((live["origin_date"] == self.last_day).all())
        self.assertTrue(live["actual_price"].isna().all())

    def test_ranges_are_nested(self):
        price = self.tables["fact_price_forecast"]
        columns = ["low_90", "low_80", "price_forecast", "high_80", "high_90"]
        self.assertTrue((price[columns].diff(axis=1).iloc[:, 1:] > 0).all().all())

    def test_tested_forecasts_have_known_outcomes(self):
        price = self.tables["fact_price_forecast"]
        tested = price[price["kind"] == "Test"].merge(
            self.facts[["coin_id", "date", "close"]], left_on=["coin_id", "forecast_date"], right_on=["coin_id", "date"], how="left")
        np.testing.assert_allclose(tested["actual_price"], tested["close"])

    def test_forecasts_do_not_use_later_days(self):
        day = self.last_day - pd.Timedelta(10, "D")
        early = update_forecasts(self.facts[self.facts["date"] <= day])
        for name in ("fact_price_forecast", "fact_volatility_forecast"):
            then, now = early[name], self.tables[name]
            columns = [c for c in then.select_dtypes("number") if not c.startswith("actual")]
            np.testing.assert_allclose(then.loc[then["kind"] == "Live", columns], now.loc[now["origin_date"] == day, columns], rtol=1e-5)


if __name__ == "__main__":
    unittest.main()
