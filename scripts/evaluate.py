# 1. how good are the latency predictions? (seen query shapes vs brand new shapes)
# 2. do the index suggestions actually help? (apply them on a copy of the db and re-time)
# -> results/evaluation.md, results/model.pkl, results/pred_vs_actual.png
import pickle
import random
import shutil
import sqlite3
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold, KFold

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")

from qlp.advisor import advise  # noqa: E402
from qlp.features import featurize, index_fanout, table_rows  # noqa: E402
from qlp.measure import run_timed  # noqa: E402

DB, OUT = ROOT / "data" / "shop.db", ROOT / "results"
SLOW_MS = 50
OUT.mkdir(exist_ok=True)


def model():
    return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=0)


con = sqlite3.connect(DB)
df = pd.read_csv(ROOT / "data" / "workload.csv")
rows, fo = table_rows(con), index_fanout(con)
X = pd.DataFrame([featurize(con, q, rows, fo)[0] for q in df.sql])
y = np.log10(df.ms + 0.01)
slow = (df.ms > SLOW_MS).to_numpy()


def cv_preds(splits):
    p = np.zeros(len(df))
    for tr, te in splits:
        p[te] = model().fit(X.iloc[tr], y.iloc[tr]).predict(X.iloc[te])
    return p


seen = cv_preds(KFold(5, shuffle=True, random_state=0).split(X))
unseen = cv_preds(GroupKFold(5).split(X, y, df.template))   # whole templates held out
heur = X["log_est_work"].to_numpy()                          # plan cost estimate, no ML


def stats(p):
    return (spearmanr(p, y)[0], 10 ** np.median(np.abs(p - y)), roc_auc_score(slow, p),
            average_precision_score(slow, p))


lines = ["# results", "",
         f"{len(df)} queries from {df.template.nunique()} templates, timed on a ~50MB sqlite db. "
         f"latency from {df.ms.min():.2f} to {df.ms.max():,.0f} ms. slow = over {SLOW_MS} ms "
         f"({slow.mean():.0%} of queries).", "",
         "| | rank corr (spearman) | typical error | slow-query ROC-AUC | slow-query PR-AUC |",
         "|---|---|---|---|---|"]
for name, p in [("model, query shapes seen in training (5-fold)", seen),
                ("model, NEW query shapes (templates held out)", unseen)]:
    sp, fac, auc, ap = stats(p)
    lines.append(f"| {name} | {sp:.3f} | {fac:.1f}x | {auc:.3f} | {ap:.3f} |")
sp, _, auc, ap = stats(heur)
lines.append(f"| baseline: plan cost estimate only (no ML) | {sp:.3f} | - | {auc:.3f} | {ap:.3f} |")
lines.append("")
lines.append("typical error = median of predicted/actual (or actual/predicted). 1.4x means usually within 40%.")

final = model().fit(X, y)
with open(OUT / "model.pkl", "wb") as f:
    pickle.dump({"model": final, "columns": list(X.columns)}, f)

# ---- does the index advice work? ----
r = random.Random(0)
by_t = {t: list(g.sql) for t, g in df.groupby("template")}
todo = {}
for t, qs in by_t.items():
    sample = r.sample(qs, min(5, len(qs)))
    for ix in advise(con, sample[0])[1]:
        todo.setdefault(ix, []).append((t, sample))

adv = []
tmp = Path(tempfile.mkdtemp())
for ix, uses in todo.items():
    copy = tmp / "copy.db"
    shutil.copy(DB, copy)
    c2 = sqlite3.connect(copy)
    c2.execute(ix)
    c2.execute("ANALYZE")
    for t, sample in uses:
        before = np.median([run_timed(con, q)[0] for q in sample])
        after = np.median([run_timed(c2, q)[0] for q in sample])
        adv.append((t, ix.split(" ON ")[1], before, after))
    c2.close()
shutil.rmtree(tmp)

lines += ["", "## index suggestions, tested", "",
          "applied each suggested index on a copy of the db and re-timed 5 queries of that template.", "",
          "| template | suggested index | before (ms) | after (ms) | speedup |", "|---|---|---|---|---|"]
for t, ix, b, a in sorted(adv, key=lambda x: -(x[2] / max(x[3], 1e-3))):
    lines.append(f"| {t} | {ix} | {b:.2f} | {a:.2f} | {b / max(a, 1e-3):.1f}x |")
(OUT / "evaluation.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:
    sys.exit()
fig, axes = plt.subplots(1, 2, figsize=(10, 4.5), sharex=True, sharey=True)
for ax, p, title in [(axes[0], seen, "seen query shapes"), (axes[1], unseen, "new query shapes")]:
    ax.scatter(y, p, s=6, alpha=0.4)
    lo, hi = y.min() - 0.3, y.max() + 0.3
    ax.plot([lo, hi], [lo, hi], color="grey", linewidth=1)
    ax.set_title(title)
    ax.set_xlabel("actual log10(ms)")
axes[0].set_ylabel("predicted log10(ms)")
fig.tight_layout()
fig.savefig(OUT / "pred_vs_actual.png", dpi=120)
