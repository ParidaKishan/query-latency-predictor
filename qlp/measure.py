# run a query against the db and time it. kills anything over `timeout` seconds
import sqlite3
import time


def run_timed(con, sql, timeout=2.0, repeats=2):
    deadline = [0.0]

    def check():   # sqlite calls this every N VM steps, returning 1 aborts the query
        return 1 if time.perf_counter() > deadline[0] else 0

    con.set_progress_handler(check, 10000)
    best = None
    for _ in range(repeats):
        deadline[0] = time.perf_counter() + timeout
        t0 = time.perf_counter()
        try:
            con.execute(sql).fetchall()
        except sqlite3.OperationalError:   # interrupted
            return timeout * 1000, True
        ms = (time.perf_counter() - t0) * 1000
        best = ms if best is None else min(best, ms)   # min of runs = least noisy
    con.set_progress_handler(None, 0)
    return best, False
