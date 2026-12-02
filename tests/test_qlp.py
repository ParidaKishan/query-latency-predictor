import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

from qlp.advisor import advise
from qlp.db import build
from qlp.features import aliases, featurize
from qlp.measure import run_timed
from qlp.workload import TEMPLATES, generate


class TestQLP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # small db so tests are quick
        cls.tmp = Path(tempfile.mkdtemp())
        build(cls.tmp / "t.db", n_customers=500, n_products=100, n_orders=3000)
        cls.con = sqlite3.connect(cls.tmp / "t.db")

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        shutil.rmtree(cls.tmp)

    def test_aliases(self):
        al = aliases("SELECT * FROM orders o JOIN order_items i ON i.order_id = o.id")
        self.assertEqual((al["o"], al["i"]), ("orders", "order_items"))

    def test_pk_lookup_is_cheap(self):
        f, steps = featurize(self.con, "SELECT * FROM orders WHERE id = 5")
        self.assertEqual(f["n_scan"], 0)
        self.assertLess(f["log_est_work"], 0.5)

    def test_full_scan_detected(self):
        f, _ = featurize(self.con, "SELECT COUNT(*) FROM orders WHERE status = 'placed'")
        self.assertEqual(f["n_scan"], 1)
        self.assertGreater(f["log_est_work"], 3)   # 3000 rows

    def test_work_grows_with_nested_loop(self):
        cheap, _ = featurize(self.con, "SELECT * FROM orders WHERE customer_id = 3")
        big, _ = featurize(self.con, "SELECT COUNT(*) FROM orders o JOIN order_items i ON i.order_id = o.id")
        self.assertGreater(big["log_est_work"], cheap["log_est_work"])

    def test_advisor_suggests_missing_index(self):
        _, ix = advise(self.con, "SELECT SUM(qty) FROM order_items WHERE product_id = 7")
        self.assertEqual(ix, ["CREATE INDEX ix_order_items_product_id ON order_items(product_id)"])

    def test_advisor_no_suggestion_if_indexed(self):
        _, ix = advise(self.con, "SELECT * FROM orders WHERE customer_id = 3")
        self.assertEqual(ix, [])

    def test_advisor_leading_wildcard(self):
        tips, ix = advise(self.con, "SELECT * FROM customers WHERE email LIKE '%12@%'")
        self.assertEqual(ix, [])   # an index wouldn't help
        self.assertTrue(any("LIKE" in t for t in tips))

    def test_timeout(self):
        # cartesian join on purpose, should get killed
        ms, timed_out = run_timed(self.con, "SELECT COUNT(*) FROM order_items a, order_items b, order_items c",
                                  timeout=0.2, repeats=1)
        self.assertTrue(timed_out)

    def test_every_template_runs(self):
        for name, sql in generate(n_per_template=1, seed=0):
            with self.subTest(name):
                self.con.execute("EXPLAIN QUERY PLAN " + sql).fetchall()
        self.assertEqual(len({n for n, _ in generate(1, 0)}), len(TEMPLATES))

    def test_workload_is_deterministic(self):
        self.assertEqual(generate(5, seed=1), generate(5, seed=1))


if __name__ == "__main__":
    unittest.main()
