import json, os, time, statistics
import pandas as pd
import psycopg2
from dotenv import load_dotenv

# 1. Update the .ipynb notebook file
NOTEBOOK_PATH = "csv_ingester_benchmark.ipynb"
if os.path.exists(NOTEBOOK_PATH):
    with open(NOTEBOOK_PATH, "r", encoding="utf-8") as f:
        nb = json.load(f)

    # Find Cell with BENCHMARK_QUERIES
    new_source = [
        "HAS_TIMESCALEDB = False  # set True if timescaledb extension is installed\n",
        "\n",
        "# ── Query definitions (Anchored to April 2026 dataset end-date) ────────────────\n",
        "# Each entry: (name, sql_template, params_dict)\n",
        "# {table} will be replaced with 'stock_prices' or 'stock_prices_tsdb'\n",
        "\n",
        "BENCHMARK_QUERIES = [\n",
        "    (\n",
        "        'range_scan_1d',\n",
        "        \"\"\"SELECT ts, open, high, low, close, volume\n",
        "           FROM {table}\n",
        "           JOIN symbols s ON s.id = symbol_id\n",
        "           WHERE s.symbol = 'AAPL'\n",
        "             AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'\n",
        "           ORDER BY ts ASC\"\"\",\n",
        "        {'symbol': 'AAPL', 'days': 1}\n",
        "    ),\n",
        "    (\n",
        "        'range_scan_7d',\n",
        "        \"\"\"SELECT ts, open, high, low, close, volume\n",
        "           FROM {table}\n",
        "           JOIN symbols s ON s.id = symbol_id\n",
        "           WHERE s.symbol = 'AAPL'\n",
        "             AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'\n",
        "           ORDER BY ts ASC\"\"\",\n",
        "        {'symbol': 'AAPL', 'days': 7}\n",
        "    ),\n",
        "    (\n",
        "        'range_scan_30d',\n",
        "        \"\"\"SELECT ts, open, high, low, close, volume\n",
        "           FROM {table}\n",
        "           JOIN symbols s ON s.id = symbol_id\n",
        "           WHERE s.symbol = 'AAPL'\n",
        "             AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'\n",
        "           ORDER BY ts ASC\"\"\",\n",
        "        {'symbol': 'AAPL', 'days': 30}\n",
        "    ),\n",
        "    (\n",
        "        'hourly_agg_30d',\n",
        "        \"\"\"SELECT\n",
        "               date_trunc('hour', ts) AS hour,\n",
        "               (ARRAY_AGG(open  ORDER BY ts))[1]    AS open,\n",
        "               MAX(high)                            AS high,\n",
        "               MIN(low)                             AS low,\n",
        "               (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close,\n",
        "               SUM(volume)                          AS volume\n",
        "           FROM {table}\n",
        "           JOIN symbols s ON s.id = symbol_id\n",
        "           WHERE s.symbol = 'AAPL'\n",
        "             AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'\n",
        "           GROUP BY hour\n",
        "           ORDER BY hour ASC\"\"\",\n",
        "        {'symbol': 'AAPL', 'days': 30}\n",
        "    ),\n",
        "    (\n",
        "        'multi_symbol_latest',\n",
        "        \"\"\"SELECT DISTINCT ON (symbol_id)\n",
        "               symbol_id, ts, close, volume\n",
        "           FROM {table}\n",
        "           WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'\n",
        "           ORDER BY symbol_id, ts DESC\"\"\",\n",
        "        {}\n",
        "    ),\n",
        "    (\n",
        "        'all_symbols_30d_agg',\n",
        "        \"\"\"SELECT\n",
        "               symbol_id,\n",
        "               COUNT(*)         AS bars,\n",
        "               MIN(low)         AS period_low,\n",
        "               MAX(high)        AS period_high,\n",
        "               SUM(volume)      AS total_volume\n",
        "           FROM {table}\n",
        "           WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'\n",
        "           GROUP BY symbol_id\n",
        "           ORDER BY symbol_id\"\"\",\n",
        "        {}\n",
        "    ),\n",
        "    (\n",
        "        'rolling_vwap_window',\n",
        "        \"\"\"SELECT ts,\n",
        "               symbol_id,\n",
        "               close,\n",
        "               AVG(close) OVER (\n",
        "                   PARTITION BY symbol_id\n",
        "                   ORDER BY ts\n",
        "                   ROWS BETWEEN 59 PRECEDING AND CURRENT ROW\n",
        "               ) AS rolling_1h_avg\n",
        "           FROM {table}\n",
        "           JOIN symbols s ON s.id = symbol_id\n",
        "           WHERE s.symbol = 'NVDA'\n",
        "             AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'\n",
        "           ORDER BY ts ASC\"\"\",\n",
        "        {'symbol': 'NVDA', 'days': 7}\n",
        "    ),\n",
        "]\n",
        "\n",
        "REPEATS = 5   # run each query N times and take median\n",
        "\n",
        "print(f'Running {len(BENCHMARK_QUERIES)} queries x {REPEATS} repeats')\n",
        "print(f'TimescaleDB available: {HAS_TIMESCALEDB}')\n",
        "print('-' * 60)\n"
    ]

    for cell in nb["cells"]:
        if cell.get("cell_type") == "code" and any("BENCHMARK_QUERIES =" in line for line in cell.get("source", [])):
            cell["source"] = new_source
            break

    with open(NOTEBOOK_PATH, "w", encoding="utf-8") as f:
        json.dump(nb, f, indent=1)
    print(f"[*] Updated {NOTEBOOK_PATH} successfully!")

# 2. Database Connection & Benchmark Run
load_dotenv("backend/.env")
conn = psycopg2.connect(
    host=os.getenv("DB_HOST", "localhost"),
    port=int(os.getenv("DB_PORT", 5432)),
    dbname=os.getenv("DB_NAME", "csvdb"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", "@psk9346")
)
conn.autocommit = False

# Clear previous benchmark runs from query_benchmark table
with conn.cursor() as cur:
    cur.execute("TRUNCATE TABLE query_benchmark RESTART IDENTITY;")
conn.commit()
print("[*] Truncated query_benchmark table for fresh benchmark run.")

BENCHMARK_QUERIES = [
    (
        'range_scan_1d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= '2026-04-13 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 1}
    ),
    (
        'range_scan_7d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 7}
    ),
    (
        'range_scan_30d',
        """SELECT ts, open, high, low, close, volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC""",
        {'symbol': 'AAPL', 'days': 30}
    ),
    (
        'hourly_agg_30d',
        """SELECT
               date_trunc('hour', ts) AS hour,
               (ARRAY_AGG(open  ORDER BY ts))[1]    AS open,
               MAX(high)                            AS high,
               MIN(low)                             AS low,
               (ARRAY_AGG(close ORDER BY ts DESC))[1] AS close,
               SUM(volume)                          AS volume
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'AAPL'
             AND ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           GROUP BY hour
           ORDER BY hour ASC""",
        {'symbol': 'AAPL', 'days': 30}
    ),
    (
        'multi_symbol_latest',
        """SELECT DISTINCT ON (symbol_id)
               symbol_id, ts, close, volume
           FROM {table}
           WHERE ts >= '2026-04-01 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY symbol_id, ts DESC""",
        {}
    ),
    (
        'all_symbols_30d_agg',
        """SELECT
               symbol_id,
               COUNT(*)         AS bars,
               MIN(low)         AS period_low,
               MAX(high)        AS period_high,
               SUM(volume)      AS total_volume
           FROM {table}
           WHERE ts >= '2026-03-15 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           GROUP BY symbol_id
           ORDER BY symbol_id""",
        {}
    ),
    (
        'rolling_vwap_window',
        """SELECT ts,
               symbol_id,
               close,
               AVG(close) OVER (
                   PARTITION BY symbol_id
                   ORDER BY ts
                   ROWS BETWEEN 59 PRECEDING AND CURRENT ROW
               ) AS rolling_1h_avg
           FROM {table}
           JOIN symbols s ON s.id = symbol_id
           WHERE s.symbol = 'NVDA'
             AND ts >= '2026-04-07 00:00:00+00' AND ts <= '2026-04-13 23:59:59+00'
           ORDER BY ts ASC""",
        {'symbol': 'NVDA', 'days': 7}
    ),
]

REPEATS = 5

def run_query_timed(conn, sql, repeats=5):
    times = []
    rows_n = 0
    for _ in range(repeats):
        with conn.cursor() as cur:
            t0 = time.perf_counter()
            cur.execute(sql)
            rows = cur.fetchall()
            elapsed = (time.perf_counter() - t0) * 1000
            times.append(elapsed)
            rows_n = len(rows)
    return statistics.median(times), rows_n

def run_explain_analyze(conn, sql):
    with conn.cursor() as cur:
        cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) {sql}")
        plan_text = '\n'.join(row[0] for row in cur.fetchall())
    plan_ms = exec_ms = None
    for line in plan_text.splitlines():
        if 'Planning Time:' in line:
            plan_ms = float(line.split(':')[1].strip().split()[0])
        if 'Execution Time:' in line:
            exec_ms = float(line.split(':')[1].strip().split()[0])
    return plan_ms, exec_ms, plan_text

INSERT_BENCH = """
    INSERT INTO query_benchmark
        (query_name, db_type, symbol, rows_returned,
         exec_ms, plan_ms, exec_only_ms, notes)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""

print(f"\n[*] Running {len(BENCHMARK_QUERIES)} queries x {REPEATS} repeats...")
print("=" * 75)

results = []
tables = [('our_db', 'stock_prices')]

for db_label, table_name in tables:
    for qname, sql_tmpl, params in BENCHMARK_QUERIES:
        sql = sql_tmpl.format(table=table_name)
        median_ms, n_rows = run_query_timed(conn, sql, REPEATS)
        plan_ms, exec_ms, _ = run_explain_analyze(conn, sql)
        symbol = params.get('symbol', None)

        print(f"  {qname:<22} | Wall: {median_ms:>7.2f} ms | Plan: {plan_ms:>5.2f} ms | Exec: {exec_ms:>6.2f} ms | Rows: {n_rows:>6,}")

        with conn.cursor() as cur:
            cur.execute(INSERT_BENCH, (
                qname, db_label, symbol, n_rows,
                round(median_ms, 3),
                round(plan_ms, 3) if plan_ms else None,
                round(exec_ms, 3) if exec_ms else None,
                f"median of {REPEATS} runs"
            ))
        conn.commit()

        results.append({
            'Query': qname,
            'DB Type': db_label,
            'Symbol': symbol if symbol else 'ALL',
            'Wall ms': round(median_ms, 2),
            'Plan ms': plan_ms,
            'Exec ms': exec_ms,
            'Rows Returned': n_rows
        })

print("\n" + "=" * 75)
print("BENCHMARK SUMMARY TABLE:")
df_res = pd.DataFrame(results)
print(df_res.to_string(index=False))

print("\n" + "=" * 75)
print("RAW ROWS IN query_benchmark TABLE:")
with conn.cursor() as cur:
    cur.execute("SELECT id, query_name, db_type, symbol, rows_returned, exec_ms, plan_ms, exec_only_ms, run_at FROM query_benchmark ORDER BY id ASC")
    db_rows = cur.fetchall()
df_db = pd.DataFrame(db_rows, columns=['id', 'query_name', 'db_type', 'symbol', 'rows_returned', 'exec_ms', 'plan_ms', 'exec_only_ms', 'run_at'])
print(df_db.to_string(index=False))

conn.close()
