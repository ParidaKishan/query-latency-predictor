# python -m qlp "SELECT ... "
# predicts latency WITHOUT running the query, then explains + suggests fixes
# add --run to actually run it afterwards and compare
import pickle
import sqlite3
import sys
from pathlib import Path

import pandas as pd

from .advisor import advise
from .db import build
from .features import featurize
from .measure import run_timed

ROOT = Path(__file__).resolve().parent.parent
DB, MODEL = ROOT / "data" / "shop.db", ROOT / "results" / "model.pkl"

args = [a for a in sys.argv[1:] if a != "--run"]
if not args:
    sys.exit('usage: python -m qlp "SELECT ..." [--run]')
sql = args[0]

if not DB.exists():
    print("no db yet, building it (few seconds)...")
    build(DB)
con = sqlite3.connect(DB)
with open(MODEL, "rb") as f:
    m = pickle.load(f)

feats, steps = featurize(con, sql)
ms = 10 ** m["model"].predict(pd.DataFrame([feats])[m["columns"]])[0]
print(f"predicted: ~{ms:,.1f} ms  ({'SLOW' if ms > 50 else 'ok'})")
print("plan:")
for s in steps:
    print("   ", s)
tips, _ = advise(con, sql)
if tips:
    print("why / what to do:")
    for t in tips:
        print("  -", t)
if "--run" in sys.argv:
    actual, timed_out = run_timed(con, sql)
    print(f"actual: {actual:,.1f} ms" + (" (timed out)" if timed_out else ""))
