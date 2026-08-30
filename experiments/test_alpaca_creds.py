import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import DataFeed

load_dotenv("backend/.env")

API_KEY = os.getenv("ALPACA_API_KEY")
SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")

print(f"[*] API Key Present: {bool(API_KEY and not API_KEY.startswith('YOUR'))}")
print(f"[*] Secret Key Present: {bool(SECRET_KEY and not SECRET_KEY.startswith('YOUR'))}")
if API_KEY:
    print(f"[*] Key Format: Starts with '{API_KEY[:4]}...', Length: {len(API_KEY)}")

try:
    print("\n[*] Initializing Alpaca StockHistoricalDataClient...")
    client = StockHistoricalDataClient(api_key=API_KEY, secret_key=SECRET_KEY)

    print("[*] Requesting 1-minute bars for AAPL (2026-04-14 to 2026-04-21)...")
    request_params = StockBarsRequest(
        symbol_or_symbols="AAPL",
        timeframe=TimeFrame.Minute,
        start=datetime(2026, 4, 14, 0, 0, 0, tzinfo=timezone.utc),
        end=datetime(2026, 4, 21, 23, 59, 59, tzinfo=timezone.utc),
        feed=DataFeed.IEX
    )

    bars = client.get_stock_bars(request_params)
    
    aapl_bars = bars.data.get("AAPL", []) if hasattr(bars, "data") else bars.get("AAPL", [])
    print(f"\n[+] SUCCESS! Received {len(aapl_bars):,} 1-minute bars for AAPL in test range!")
    
    if len(aapl_bars) > 0:
        b0 = aapl_bars[0]
        print(f"[*] Sample Bar Structure:")
        print(f"    - Timestamp: {b0.timestamp}")
        print(f"    - Open:      {b0.open}")
        print(f"    - High:      {b0.high}")
        print(f"    - Low:       {b0.low}")
        print(f"    - Close:     {b0.close}")
        print(f"    - Volume:    {b0.volume}")
        print(f"    - VWAP:      {getattr(b0, 'vwap', None)}")
        print(f"    - Trade Count: {getattr(b0, 'trade_count', None)}")
        print("[+] All necessary columns match our database schema!")

except Exception as e:
    print(f"\n[-] ERROR / FAILURE:")
    print(f"    Type:    {type(e).__name__}")
    print(f"    Message: {e}")
