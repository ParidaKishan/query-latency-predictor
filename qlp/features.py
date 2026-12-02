# turn a query into numbers the model can use
# two sources:
#   1. the SQL text itself (joins, group by, limit, LIKE '%..', functions on columns...)
#   2. sqlite's EXPLAIN QUERY PLAN - this is the important one, it says whether each
#      table gets SCANned (read fully) or SEARCHed with an index
# note: none of this runs the query, EXPLAIN is basically free
import math
import re

TABLES = ["customers", "products", "orders", "order_items"]


def table_rows(con):
    return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}


def index_fanout(con):
    # sqlite_stat1 (filled by ANALYZE) says "300000 15" for ix_orders_customer =
    # 300k rows, ~15 rows per customer_id. that's how many rows one index lookup returns
    out = {}
    for _tbl, idx, stat in con.execute("SELECT tbl, idx, stat FROM sqlite_stat1"):
        parts = stat.split()
        if idx and len(parts) > 1:
            out[idx] = int(parts[1])
    return out


def estimate_work(steps, rows, fanout, al):
    # rough nested-loop cost: each top level SCAN/SEARCH multiplies the rows flowing through.
    # work = rows touched summed over the loop levels. correlated subqueries run once per outer row
    # (this is basically what a query planner's cost model does, just way dumber)
    flowing, work = 1.0, 0.0
    for parent, step in steps:
        if not (step.startswith("SCAN ") or step.startswith("SEARCH ")):
            continue
        name = step.split()[1]
        n = rows.get(al.get(name, name), 1000)
        if step.startswith("SCAN "):
            per = n
        elif "PRIMARY KEY" in step:
            per = 1
        else:
            m = re.search(r"INDEX (\w+)", step)
            per = fanout.get(m.group(1), 10) if m else 10
            if ">" in step or "<" in step:   # range on the index, guess a quarter of the table
                per = max(per, n / 4)
        if parent == 0:
            flowing *= per
            work += flowing
        else:   # inside a subquery: runs once per row flowing in the outer query
            work += flowing * per
    return work, flowing


def aliases(sql):
    # "FROM orders o JOIN order_items i" -> {"o": "orders", "i": "order_items", "orders": "orders", ...}
    out = {t: t for t in TABLES}
    for t, a in re.findall(r"\b(customers|products|orders|order_items)\s+(?:AS\s+)?([a-z])\b", sql, re.I):
        out[a] = t
    return out


def plan(con, sql):
    # (parent id, text) per step. parent 0 = top level of the query
    return [(row[1], row[3]) for row in con.execute("EXPLAIN QUERY PLAN " + sql)]


def featurize(con, sql, rows=None, fanout=None):
    rows = rows or table_rows(con)
    fanout = fanout if fanout is not None else index_fanout(con)
    s = sql.upper()
    al = aliases(sql)
    tree = plan(con, sql)
    steps = [text for _, text in tree]
    work, out_rows = estimate_work(tree, rows, fanout, al)

    f = {
        "n_joins": s.count(" JOIN "),
        "has_where": int(" WHERE " in s),
        "n_preds": len(re.findall(r"\bAND\b|\bOR\b", s)) + int(" WHERE " in s),
        "has_group": int("GROUP BY" in s),
        "has_order": int("ORDER BY" in s),
        "has_distinct": int("DISTINCT" in s),
        "has_limit": int("LIMIT" in s),
        "log_limit": math.log10(int(m.group(1))) if (m := re.search(r"LIMIT (\d+)", s)) else -1,
        "leading_wildcard": int("LIKE '%" in s),
        "func_in_where": int(bool(re.search(r"WHERE[^;]*\b(STRFTIME|SUBSTR|LOWER|UPPER)\(", s))),
        "has_subquery": int(s.count("SELECT") > 1),
        "n_scan": 0, "n_search": 0, "n_temp_btree": 0, "correlated": 0, "bloom": 0,
        "scan_covering": 0, "log_rows_scanned": 0.0, "max_log_rows_scanned": 0.0,
        "scan_then_search": 0, "log_nested_work": 0.0,
        "log_est_work": math.log10(work + 1), "log_est_rows_out": math.log10(out_rows + 1),
        # LIMIT only saves time if nothing has to be sorted/grouped first
        "limit_can_stop_early": int("LIMIT" in s and "ORDER BY" not in s and "GROUP BY" not in s
                                    and "DISTINCT" not in s),
    }
    scanned = []
    for i, step in enumerate(steps):
        if step.startswith("SCAN "):
            f["n_scan"] += 1
            name = step.split()[1]
            n = rows.get(al.get(name, name), 1000)
            scanned.append(n)
            if "COVERING INDEX" in step:
                f["scan_covering"] = 1
            # a full scan followed by index lookups = nested loop over every scanned row
            if i + 1 < len(steps) and steps[i + 1].startswith("SEARCH"):
                f["scan_then_search"] = 1
                f["log_nested_work"] = max(f["log_nested_work"], math.log10(n + 1))
        elif step.startswith("SEARCH "):
            f["n_search"] += 1
        if "TEMP B-TREE" in step:
            f["n_temp_btree"] += 1
        if "CORRELATED" in step:
            f["correlated"] = 1
        if "BLOOM FILTER" in step:
            f["bloom"] = 1
    if scanned:
        f["log_rows_scanned"] = math.log10(sum(scanned) + 1)
        f["max_log_rows_scanned"] = math.log10(max(scanned) + 1)
    return f, steps
