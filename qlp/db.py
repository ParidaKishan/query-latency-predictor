# builds a fake e-commerce db in sqlite so we have something to run queries against
# customers 20k, products 2k, orders 300k, order_items ~900k
# indexes on purpose: some columns have one, some don't (that's half the point)
import random
import sqlite3
from pathlib import Path

CITIES = ["Boston", "Chicago", "Austin", "Seattle", "Denver", "Miami", "Phoenix", "Atlanta"]
CATS = ["electronics", "home", "toys", "books", "garden", "sports", "beauty", "grocery"]
STATUS = ["placed", "shipped", "delivered", "returned", "cancelled"]


def build(path, n_customers=20000, n_products=2000, n_orders=300000, seed=1):
    path = Path(path)
    if path.exists():
        path.unlink()
    rng = random.Random(seed)
    con = sqlite3.connect(path)
    c = con.cursor()
    c.executescript("""
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT, city TEXT, signup_date TEXT);
        CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, order_date TEXT,
                             status TEXT, total REAL);
        CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER,
                                  qty INTEGER, unit_price REAL);
    """)
    c.executemany("INSERT INTO customers VALUES (?,?,?,?,?)", [
        (i, f"cust{i}", f"cust{i}@mail.com", rng.choice(CITIES),
         f"20{rng.randint(18, 24)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}")
        for i in range(1, n_customers + 1)])
    c.executemany("INSERT INTO products VALUES (?,?,?,?)", [
        (i, f"prod{i}", rng.choice(CATS), round(rng.uniform(2, 400), 2)) for i in range(1, n_products + 1)])

    orders, items, item_id = [], [], 1
    for oid in range(1, n_orders + 1):
        n = rng.randint(1, 5)
        tot = 0.0
        for _ in range(n):
            pid, qty = rng.randint(1, n_products), rng.randint(1, 4)
            price = round(rng.uniform(2, 400), 2)
            items.append((item_id, oid, pid, qty, price))
            item_id += 1
            tot += qty * price
        orders.append((oid, rng.randint(1, n_customers),
                       f"202{rng.randint(2, 5)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
                       rng.choice(STATUS), round(tot, 2)))
    c.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", orders)
    c.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", items)

    # indexed: orders.customer_id, order_items.order_id, products.category
    # NOT indexed: orders.order_date, orders.status, order_items.product_id, customers.city/email
    c.executescript("""
        CREATE INDEX ix_orders_customer ON orders(customer_id);
        CREATE INDEX ix_items_order ON order_items(order_id);
        CREATE INDEX ix_products_cat ON products(category);
    """)
    con.commit()
    c.execute("ANALYZE")
    con.close()
    return path
