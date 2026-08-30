import time, statistics
import pandas as pd
import psycopg2
from dotenv import load_dotenv

load_dotenv("backend/.env")

conn = psycopg2.connect(
    host="localhost",
    port=5432,
    dbname="csvdb",
    user="postgres",
    password="@psk9346"
)

# Realistic queries anchored to the dataset's actual active 2026 dates (e.g. April 2026)
REALISTIC_QUERIES = [
    (
        "range_scan_1d (actual rows)",
        """SELECT ts, open, high, low, close, volume
           FROM stock_prices
           WHERE symbol_id = 1
             AND ts >= '2026-04-12 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC"""
    ),
    (
        "range_scan_7d (actual rows)",
        """SELECT ts, open, high, low, close, volume
           FROM stock_prices
           WHERE symbol_id = 1
             AND ts >= '2026-04-06 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC"""
    ),
    (
        "range_scan_30d (actual rows)",
        """SELECT ts, open, high, low, close, volume
           FROM stock_prices
           WHERE symbol_id = 1
             AND ts >= '2026-03-14 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC"""
    ),
    (
        "hourly_agg_30d (actual rows)",
        """SELECT
               date_trunc('hour', ts) AS hour,
               (ARRAY_AGG(open  ORDER BY ts))[1]    AS open,
               MAX(high)                            AS high,
               MIN(low)                             AS low,
               (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close,
               SUM(volume)                          AS volume
           FROM stock_prices
           WHERE symbol_id = 1
             AND ts >= '2026-03-14 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           GROUP BY hour
           ORDER BY hour ASC"""
    ),
    (
        "rolling_vwap_7d (actual rows)",
        """SELECT ts,
               symbol_id,
               close,
               AVG(close) OVER (
                   PARTITION BY symbol_id
                   ORDER BY ts
                   ROWS BETWEEN 59 PRECEDING AND CURRENT ROW
               ) AS rolling_1h_avg
           FROM stock_prices
           WHERE symbol_id = 6
             AND ts >= '2026-04-06 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC"""
    )
]

print("Realistic Active Data Performance (on actual rows):")
for name, sql in REALISTIC_QUERIES:
    times = []
    rows_n = 0
    for _ in range(5):
        t0 = time.perf_counter()
        with conn.cursor() as cur:
            cur.execute(sql)
            rows = cur.fetchall()
            rows_n = len(rows)
        times.append((time.perf_counter() - t0) * 1000)
    print(f"  {name:<30} | {statistics.median(times):>6.2f} ms | Rows: {rows_n:>6}")

conn.close()
