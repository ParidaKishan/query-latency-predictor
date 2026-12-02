# build the db (if needed), generate the workload and time every query -> data/workload.csv
# resumable: queries already in the csv are skipped, so ctrl+c is fine
import argparse
import csv
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from qlp.db import build  # noqa: E402
from qlp.measure import run_timed  # noqa: E402
from qlp.workload import generate  # noqa: E402

DB, OUT = ROOT / "data" / "shop.db", ROOT / "data" / "workload.csv"

ap = argparse.ArgumentParser()
ap.add_argument("--max-seconds", type=float, default=0)
args = ap.parse_args()

if not DB.exists():
    print("building db...")
    build(DB)

done = set()
if OUT.exists():
    with OUT.open(newline="") as f:
        done = {r["sql"] for r in csv.DictReader(f)}

con = sqlite3.connect(DB)
new_file = not OUT.exists()
t0 = time.perf_counter()
with OUT.open("a", newline="") as f:
    w = csv.writer(f)
    if new_file:
        w.writerow(["template", "sql", "ms", "timed_out"])
    for template, sql in generate():
        if sql in done:
            continue
        if args.max_seconds and time.perf_counter() - t0 > args.max_seconds:
            sys.exit("time limit hit, rerun to continue")
        ms, to = run_timed(con, sql)
        w.writerow([template, sql, round(ms, 4), int(to)])
        f.flush()
print("done:", sum(1 for _ in OUT.open()) - 1, "queries")
