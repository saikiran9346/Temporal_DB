import os
import psycopg2
from dotenv import load_dotenv

load_dotenv("backend/.env")

conn = psycopg2.connect(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", 5432)),
    dbname=os.getenv("DB_NAME", "csvdb"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", "@psk9346")
)
cur = conn.cursor()

cur.execute("SELECT extname FROM pg_extension")
print("Installed Extensions:", [r[0] for r in cur.fetchall()])

cur.execute("SELECT COUNT(*) FROM stock_prices")
print("stock_prices row count:", cur.fetchone()[0])

cur.execute("SELECT COUNT(*) FROM stock_prices_tsdb")
print("stock_prices_tsdb row count:", cur.fetchone()[0])

cur.execute("SELECT COUNT(*) FROM query_benchmark")
print("query_benchmark row count:", cur.fetchone()[0])

cur.execute("SELECT MIN(ts), MAX(ts) FROM stock_prices")
print("Data Date Range in DB:", cur.fetchone())

conn.close()
