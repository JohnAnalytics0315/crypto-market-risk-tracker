from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
EXPORT_DIR = ROOT / "data" / "export"
MODEL_DIR = ROOT / "models"
DB_PATH = ROOT / "data" / "crypto.db"

COINGECKO_URL = "https://api.coingecko.com/api/v3"
BINANCE_URL = "https://data-api.binance.vision/api/v3"
COINGECKO_MAX_DAYS = 365
OVERLAP_DAYS = 5
HISTORY_START = "2017-08-17"

COINS = [
    {"coin_id": "bitcoin", "symbol": "BTC", "coin_name": "Bitcoin", "pair": "BTCUSDT"},
    {"coin_id": "ethereum", "symbol": "ETH", "coin_name": "Ethereum", "pair": "ETHUSDT"},
    {"coin_id": "binancecoin", "symbol": "BNB", "coin_name": "BNB", "pair": "BNBUSDT"},
    {"coin_id": "ripple", "symbol": "XRP", "coin_name": "XRP", "pair": "XRPUSDT"},
    {"coin_id": "solana", "symbol": "SOL", "coin_name": "Solana", "pair": "SOLUSDT"},
    {"coin_id": "tron", "symbol": "TRX", "coin_name": "TRON", "pair": "TRXUSDT"},
    {"coin_id": "zcash", "symbol": "ZEC", "coin_name": "Zcash", "pair": "ZECUSDT"},
    {"coin_id": "dogecoin", "symbol": "DOGE", "coin_name": "Dogecoin", "pair": "DOGEUSDT"},
    {"coin_id": "chainlink", "symbol": "LINK", "coin_name": "Chainlink", "pair": "LINKUSDT"},
    {"coin_id": "cardano", "symbol": "ADA", "coin_name": "Cardano", "pair": "ADAUSDT"},
]
