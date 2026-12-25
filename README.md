# Crypto Market Tracker

A daily pipeline, a tested forecasting model and a four-page Power BI report for ten large cryptocurrencies.

**Question behind the project:** did taking more risk pay off?

![Overview page](docs/overview.jpg)

Charts use price data from [Binance Vision](https://data.binance.vision/) and market cap data. [Powered by CoinGecko](https://www.coingecko.com).

## Findings

Figures cover the 12 months to 24 December 2026.

- **Risk was not rewarded.** Eight of ten coins lost value. Leaving Zcash aside, the more a coin's price swung, the more it lost (correlation of -0.88 across nine coins). Zcash is the exception: the wildest coin, and the only large gain at +80%.
- **The combined value of the ten coins fell 44%,** from $2.48 trillion to $1.39 trillion. Bitcoin makes up 71% of what is left.
- **Holding several coins gave little protection.** Eight of the ten rise and fall together closely. TRON and Zcash follow the others least.
- **Nine of ten coins sit more than half below their record price.** TRON is the exception at 36% below.
- **Volatility can be forecast, price direction cannot.** The neural network cut volatility error by 16% on unseen data. No model beat "same price as today", so the report shows a tested price range instead of a single predicted price.

Ten coins over one year is a small sample. The findings describe this period and are not a general rule.

## Report

| Page | What it answers |
|---|---|
| **Overview** | Which coins gained or lost, and what are the ten worth together? |
| **Coin** | How did one coin move over the past year, day by day? |
| **Risk** | Which coins move together, and how far has each one fallen? |
| **Forecast** | What range is likely over the next 7 days, and how well did past ranges hold? |

![Coin page](docs/coin.jpg)

![Risk page](docs/risk.jpg)

![Forecast page](docs/forecast.jpg)

## How it works

![Pipeline diagram](docs/pipeline.png)

| Folder | Contents |
|---|---|
| `src` | Download, cleaning, calculations, forecasts and the daily run |
| `notebooks` | Model tuning, training and testing, with charts |
| `models` | The trained networks and price range settings |
| `data` | SQLite database, CSV files for Power BI and raw downloads. Created by the pipeline, not included here |
| `powerbi` | Power BI project (PBIP) with 8 tables and 46 measures |
| `scripts` | Daily schedule for Windows |
| `tests` | Automated tests for the pipeline and forecasts |

**Data checks.** Every run looks for duplicate days, impossible prices and coins without the latest day. If one of these is found, the run stops, the previous results stay in place and the problem is written to the run log. Missing days are counted in the `data_quality` table of the database.

**Safe to repeat.** Running the pipeline twice updates existing rows instead of adding duplicates.

## Forecast results

Measured on 365 days that were not used for training or tuning.

| Forecast | Average error | Compared with a simple guess |
|---|---|---|
| Volatility, next 7 days | 17.4 percentage points | **15.8% lower error** |
| Price, 1 day ahead | 2.4% | Same, because the simple guess is used |
| Price, 7 days ahead | 6.7% | Same, because the simple guess is used |

The simple guess is that price stays at today's level and volatility stays at its level of the last 7 days.

| Price range | How often the real price landed inside |
|---|---|
| 80% range | 80.8% |
| 90% range | 89.5% |

The range results also include days added by the daily update, up to 24 December 2026.

**Overfitting check.** The limit set before training allowed the volatility advantage to shrink by 10 points from training to test. It shrank by 11.4, so this check failed narrowly and is reported as a fail in the notebook. The network still beat the simple guess in all five unseen years tested, by 13% to 28%.

## Run it

Needs Windows, Python 3.13 and Power BI Desktop.

1. Download this project with **Code > Download ZIP** and unzip it. Open PowerShell in the unzipped folder and install the packages.

   ```powershell
   pip install -r requirements.txt
   ```

2. Download the data and make the forecasts. This takes about 3 minutes, and no API key is needed. Do this before opening the report, because the data files are not part of the download.

   ```powershell
   python src\run_pipeline.py
   ```

3. Open `powerbi\Crypto Market Tracker.pbip`. The report is empty at first. Go to **Transform data > Edit parameters** and set `ProjectFolder` to the folder that contains this README.

4. Press **Refresh** in Power BI. The charts use the Deneb visual, which Power BI downloads the first time, so an internet connection is needed.

**Daily update.** This adds a Windows task that runs the pipeline every day. The default time is 9:00 AM.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\schedule_daily_update.ps1 -At 09:00
```

The crypto day closes at midnight UTC, so pick a time at least an hour after that. The task updates the data files. Power BI Desktop shows the new day after **Refresh** is pressed.

To remove the task:

```powershell
Unregister-ScheduledTask -TaskName "Crypto Market Tracker daily update"
```

**Tests**

```powershell
python tests\test_pipeline.py
```

**Retraining.** The daily update reuses the saved model. Running `notebooks\crypto_forecasting.ipynb` trains it again on newer data, which is worth doing about once a year.

## Limitations

- The ten coins were chosen because they are large today. Coins that failed are missing, which makes past results look better than they were.
- Free market cap data covers only the last 365 days. A new download starts later than the one used here, so its combined value and yearly change differ slightly.
- Prices are quoted in USDT, which can differ slightly from US dollars.
- Sudden jumps caused by news cannot be predicted from past prices.
- This is a portfolio project, not financial advice.

## Sources and licence

- **Prices and volume:** [Binance Vision](https://data.binance.vision/), used under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) and the Binance Vision Dataset Terms.
- **Market cap:** [Powered by CoinGecko](https://www.coingecko.com).

The charts, figures and trained model in this project are based on this data. They are shared under the same CC BY-NC-SA 4.0 licence, for non-commercial use only. Raw data is not shared here. This project is not connected to or endorsed by Binance or CoinGecko.
