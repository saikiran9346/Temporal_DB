import os, shutil

ROOT_DIR = r"c:\Users\pachi\Downloads\Projects\TemporalDB"
EXP_DIR = os.path.join(ROOT_DIR, "experiments")

os.makedirs(EXP_DIR, exist_ok=True)

SCRIPTS_TO_MOVE = [
    "bench_realistic.py",
    "bulk_load.py",
    "check_db.py",
    "cleanup_dataset.py",
    "fetch_and_append_yfinance.py",
    "run_benchmark.py",
    "run_original_now_benchmark.py",
    "setup_timescaledb_and_benchmark.py",
    "streamer.py",
    "test_alpaca_creds.py",
    "test_v2_improvements.py",
    "update_notebook_and_run.py",
    "add_section6_to_notebook.py"
]

print("[*] Moving exploration scripts to experiments/ folder...")
for script in SCRIPTS_TO_MOVE:
    src = os.path.join(ROOT_DIR, script)
    dst = os.path.join(EXP_DIR, script)
    if os.path.exists(src):
        shutil.move(src, dst)
        print(f"  --> Moved {script} -> experiments/{script}")

print("\n[*] Project reorganization complete!")
