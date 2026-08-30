import json

NOTEBOOK_PATH = "csv_ingester_benchmark.ipynb"
with open(NOTEBOOK_PATH, "r", encoding="utf-8") as f:
    nb = json.load(f)

# Update Cell 3
for cell in nb["cells"]:
    if cell.get("cell_type") == "code" and any("DB_CONFIG" in l for l in cell.get("source", [])):
        cell["source"] = [
            "import time, math, os, sys\n",
            "import pandas as pd\n",
            "import psycopg2\n",
            "import psycopg2.extras\n",
            "from datetime import datetime, timezone\n",
            "from tqdm.notebook import tqdm\n",
            "from dotenv import load_dotenv\n",
            "\n",
            "load_dotenv('backend/.env')\n",
            "\n",
            "# ── DB connection — loaded from .env ──────────────────────────\n",
            "DB_CONFIG = dict(\n",
            "    host     = os.getenv('DB_HOST', 'localhost'),\n",
            "    port     = int(os.getenv('DB_PORT', 5432)),\n",
            "    dbname   = os.getenv('DB_NAME', 'csvdb'),\n",
            "    user     = os.getenv('DB_USER', 'postgres'),\n",
            "    password = os.getenv('DB_PASSWORD', '@psk9346'),\n",
            ")\n",
            "\n",
            "CSV_PATH       = 'stock_prices_1min_latest.csv'\n",
            "\n",
            "# How many CSV rows to insert per batch\n",
            "BATCH_SIZE     = 200 * 8\n",
            "SLEEP_INTERVAL = 2.0\n",
            "MAX_BATCHES    = None\n",
            "\n",
            "def get_conn():\n",
            "    conn = psycopg2.connect(**DB_CONFIG)\n",
            "    conn.autocommit = False\n",
            "    return conn\n",
            "\n",
            "# Test connection\n",
            "with get_conn() as conn:\n",
            "    with conn.cursor() as cur:\n",
            "        cur.execute('SELECT version()')\n",
            "        print('Connected:', cur.fetchone()[0][:60])\n"
        ]
        break

with open(NOTEBOOK_PATH, "w", encoding="utf-8") as f:
    json.dump(nb, f, indent=1)

print("[+] Updated Cell 3 DB_CONFIG in notebook successfully!")
