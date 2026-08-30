import json, os, sys, traceback, io
from dotenv import load_dotenv

# Ensure UTF-8 stdout
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

load_dotenv("backend/.env")

NOTEBOOK_PATH = "csv_ingester_benchmark.ipynb"
with open(NOTEBOOK_PATH, "r", encoding="utf-8") as f:
    nb = json.load(f)

print(f"[*] Total Notebook Cells: {len(nb['cells'])}")
globs = {
    '__name__': '__main__',
    'DB_PASSWORD': os.getenv('DB_PASSWORD', '@psk9346')
}

success_count = 0
for i, cell in enumerate(nb["cells"]):
    if cell.get("cell_type") == "code":
        source_lines = [l for l in cell.get("source", []) if not l.strip().startswith("!") and not l.strip().startswith("%")]
        code = "".join(source_lines)
        if not code.strip():
            continue
        try:
            exec(compile(code, f"cell_{i}", "exec"), globs)
            success_count += 1
            print(f"  [+] Cell {i:>2}: OK")
        except Exception as e:
            print(f"  [-] Cell {i:>2}: FAILED -> {e}")
            traceback.print_exc()
            sys.exit(1)

print(f"\n[+] SUCCESS: All {success_count} executable code cells in {NOTEBOOK_PATH} executed cleanly with 0 errors!")
