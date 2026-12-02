# random queries from a bunch of templates, the kind of stuff you see in a real BI/analytics workload
# each template has a name so we can hold out whole query shapes when testing (see evaluate.py)
import random

CITIES = ["Boston", "Chicago", "Austin", "Seattle", "Denver", "Miami", "Phoenix", "Atlanta"]
CATS = ["electronics", "home", "toys", "books", "garden", "sports", "beauty", "grocery"]
STATUS = ["placed", "shipped", "delivered", "returned", "cancelled"]


def _date(r):
    return f"202{r.randint(2, 5)}-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"


def _lim(r):
    return r.choice(["", "", f" LIMIT {r.choice([10, 50, 100])}"])


TEMPLATES = {
    "pk_lookup": lambda r: f"SELECT * FROM orders WHERE id = {r.randint(1, 300000)}",
    "customer_orders": lambda r: f"SELECT * FROM orders WHERE customer_id = {r.randint(1, 20000)}",
    "status_filter": lambda r: f"SELECT COUNT(*) FROM orders WHERE status = '{r.choice(STATUS)}'",
    "date_range": lambda r: f"SELECT id, total FROM orders WHERE order_date BETWEEN '{_date(r)}' AND '{_date(r)}'" + _lim(r),
    "email_like": lambda r: f"SELECT * FROM customers WHERE email LIKE '%{r.randint(1, 999)}@%'",
    "city_customers": lambda r: f"SELECT COUNT(*) FROM customers WHERE city = '{r.choice(CITIES)}'",
    "order_with_items": lambda r: (f"SELECT o.id, i.product_id, i.qty FROM orders o JOIN order_items i "
                                   f"ON i.order_id = o.id WHERE o.customer_id = {r.randint(1, 20000)}"),
    "revenue_by_category": lambda r: ("SELECT p.category, SUM(i.qty * i.unit_price) AS rev FROM order_items i "
                                      "JOIN products p ON p.id = i.product_id GROUP BY p.category"),
    "category_items": lambda r: (f"SELECT COUNT(*) FROM order_items i JOIN products p ON p.id = i.product_id "
                                 f"WHERE p.category = '{r.choice(CATS)}'"),
    "product_buyers": lambda r: (f"SELECT DISTINCT o.customer_id FROM order_items i JOIN orders o ON o.id = i.order_id "
                                 f"WHERE i.product_id = {r.randint(1, 2000)}"),
    "monthly_sales": lambda r: ("SELECT substr(order_date, 1, 7) AS m, COUNT(*), SUM(total) FROM orders "
                                f"WHERE status != '{r.choice(STATUS)}' GROUP BY m ORDER BY m"),
    "top_customers": lambda r: (f"SELECT customer_id, SUM(total) s FROM orders GROUP BY customer_id "
                                f"ORDER BY s DESC LIMIT {r.choice([5, 10, 50])}"),
    "year_function": lambda r: f"SELECT COUNT(*) FROM orders WHERE strftime('%Y', order_date) = '202{r.randint(2, 5)}'",
    "city_revenue": lambda r: (f"SELECT c.city, SUM(o.total) FROM orders o JOIN customers c ON c.id = o.customer_id "
                               f"WHERE o.order_date >= '{_date(r)}' GROUP BY c.city"),
    "in_subquery": lambda r: (f"SELECT COUNT(*) FROM orders WHERE customer_id IN "
                              f"(SELECT id FROM customers WHERE city = '{r.choice(CITIES)}')"),
    "big_orders_items": lambda r: (f"SELECT o.id, COUNT(i.id) FROM orders o JOIN order_items i ON i.order_id = o.id "
                                   f"WHERE o.total > {r.randint(1500, 3500)} GROUP BY o.id" + _lim(r)),
    "recent_orders_sorted": lambda r: f"SELECT * FROM orders ORDER BY order_date DESC LIMIT {r.choice([10, 100])}",
    "correlated_last_order": lambda r: (f"SELECT c.id, (SELECT MAX(order_date) FROM orders o WHERE o.customer_id = c.id) "
                                        f"FROM customers c WHERE c.city = '{r.choice(CITIES)}'" + _lim(r)),
    # --- added a second batch later so there are enough query shapes to hold some out ---
    "signup_range": lambda r: f"SELECT COUNT(*) FROM customers WHERE signup_date >= '{_date(r).replace('202', '201', 1)}'",
    "customer_id_range": lambda r: (lambda a: f"SELECT SUM(total) FROM orders WHERE customer_id BETWEEN {a} AND {a + r.choice([10, 100, 1000])}")(r.randint(1, 18000)),
    "items_by_product": lambda r: f"SELECT SUM(qty) FROM order_items WHERE product_id = {r.randint(1, 2000)}",
    "expensive_products_sold": lambda r: (f"SELECT COUNT(*) FROM order_items i JOIN products p ON p.id = i.product_id "
                                          f"WHERE p.price > {r.randint(300, 395)}"),
    "status_and_date": lambda r: (f"SELECT COUNT(*) FROM orders WHERE status = '{r.choice(STATUS)}' "
                                  f"AND order_date >= '{_date(r)}'"),
    "having_big_spenders": lambda r: (f"SELECT customer_id FROM orders GROUP BY customer_id "
                                      f"HAVING SUM(total) > {r.randint(15000, 40000)}"),
    "customers_no_orders": lambda r: ("SELECT c.id FROM customers c LEFT JOIN orders o ON o.customer_id = c.id "
                                      f"WHERE o.id IS NULL AND c.city = '{r.choice(CITIES)}'"),
    "exists_returned": lambda r: (f"SELECT COUNT(*) FROM customers c WHERE c.city = '{r.choice(CITIES)}' AND EXISTS "
                                  "(SELECT 1 FROM orders o WHERE o.customer_id = c.id AND o.status = 'returned')"),
    "category_avg_price": lambda r: "SELECT category, AVG(price), COUNT(*) FROM products GROUP BY category",
    "top_products": lambda r: (f"SELECT product_id, SUM(qty) q FROM order_items GROUP BY product_id "
                               f"ORDER BY q DESC LIMIT {r.choice([5, 20])}"),
    "orders_of_city_customers": lambda r: (f"SELECT o.id, o.total FROM customers c JOIN orders o ON o.customer_id = c.id "
                                           f"WHERE c.city = '{r.choice(CITIES)}'" + _lim(r)),
    "three_way_join": lambda r: (f"SELECT p.category, COUNT(*) FROM customers c JOIN orders o ON o.customer_id = c.id "
                                 f"JOIN order_items i ON i.order_id = o.id JOIN products p ON p.id = i.product_id "
                                 f"WHERE c.id = {r.randint(1, 20000)} GROUP BY p.category"),
}


def generate(n_per_template=60, seed=3):
    r = random.Random(seed)
    out = []
    for name, make in TEMPLATES.items():
        seen = set()
        for _ in range(n_per_template * 3):   # try a few times to get distinct queries
            q = make(r)
            if q not in seen:
                seen.add(q)
                out.append((name, q))
            if len(seen) >= n_per_template:
                break
    return out
