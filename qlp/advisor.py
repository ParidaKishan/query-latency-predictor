# explains WHY a query is slow and suggests a fix. rule based on purpose - the model says
# how slow, these say what to do about it
import re

from .features import TABLES, aliases, plan


def existing_index_cols(con):
    cols = set()
    for t in TABLES:
        for _, idx, *_ in con.execute(f"PRAGMA index_list({t})"):
            for row in con.execute(f"PRAGMA index_info({idx})"):
                cols.add((t, row[2]))
        cols.add((t, "id"))   # rowid / primary key
    return cols


def filter_columns(sql):
    # columns compared to a constant in WHERE / ON: "o.status = 'x'", "order_date >= '..'", "x BETWEEN"
    where = sql.split("WHERE", 1)[1] if "WHERE" in sql.upper() else ""
    where = re.split(r"\b(GROUP BY|ORDER BY|LIMIT)\b", where, flags=re.I)[0]
    return re.findall(r"\b(?:([a-z])\.)?([a-z_]+)\s*(?:=|>=|<=|>|<|BETWEEN)\s*['\d]", where, re.I)


def advise(con, sql):
    tips = []
    s = sql.upper()
    if "LIKE '%" in s:
        tips.append("LIKE with a leading % can't use an index, every row gets checked")
    if re.search(r"WHERE[^;]*\b(STRFTIME|SUBSTR)\([^)]*ORDER_DATE", s):
        tips.append("function on order_date in WHERE hides the column from indexes - "
                    "use a range instead, e.g. order_date >= '2024-01-01' AND order_date < '2025-01-01'")

    al = aliases(sql)
    steps = [text for _, text in plan(con, sql)]
    scanned = {al.get(st.split()[1], st.split()[1]) for st in steps
               if st.startswith("SCAN ") and "COVERING INDEX" not in st}
    if any("CORRELATED" in st for st in steps):
        tips.append("correlated subquery runs once per outer row - try a JOIN + GROUP BY instead")
    if any("TEMP B-TREE" in st for st in steps):
        tips.append("needs a temp b-tree to sort/group (fine for small results, slow for big ones)")

    have = existing_index_cols(con)
    suggested = []
    if "LIKE '%" not in s:
        for a, col in filter_columns(sql):
            for t in ([al.get(a)] if a else TABLES):
                if t is None or (t, col) in have:
                    continue
                cols_of_t = {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
                if col in cols_of_t and (t in scanned or any(st.startswith("SCAN") for st in steps)):
                    ix = f"CREATE INDEX ix_{t}_{col} ON {t}({col})"
                    if ix not in suggested:
                        suggested.append(ix)
    for ix in suggested:
        tips.append("no index on the filtered column, try: " + ix)
    full = sorted(t for t in scanned)
    if full:
        tips.insert(0, "full table scan on: " + ", ".join(full))
    return tips, suggested
