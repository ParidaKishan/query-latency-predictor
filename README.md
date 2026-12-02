# query-latency-predictor

Predicts how slow a SQL query is going to be **before running it**, tells you why, and suggests a fix.

```
$ python -m qlp "SELECT DISTINCT o.customer_id FROM order_items i JOIN orders o ON o.id = i.order_id WHERE i.product_id = 42" --run
predicted: ~573.3 ms  (SLOW)
plan:
    SCAN o USING COVERING INDEX ix_orders_customer
    SEARCH i USING INDEX ix_items_order (order_id=?)
why / what to do:
  - no index on the filtered column, try: CREATE INDEX ix_order_items_product_id ON order_items(product_id)
actual: 621.7 ms
```

Why: on a real warehouse a bad query isn't just slow, it costs money (Snowflake / BigQuery bill by compute or bytes scanned). Catching it before it runs, and saying what to change, is way more useful than a dashboard that shows it after.

## how it works

1. **db**: fake e-commerce data in sqlite (20k customers, 2k products, 300k orders, ~900k order items). Some columns indexed, some not, on purpose.
2. **workload**: 30 query templates (lookups, joins, group bys, subqueries, LIKE, date functions...) -> 1,022 random queries, each timed (best of 2, killed after 2s).
3. **features**: from the SQL text (joins, group by, limit, leading `%`, functions in WHERE) and from `EXPLAIN QUERY PLAN`, which is free to run. The plan says whether each table is SCANned (read fully) or SEARCHed with an index. I also built a rough nested-loop cost estimate from the plan plus `sqlite_stat1` (rows per index key), i.e. a dumb version of what a real query planner does.
4. **model**: gradient boosting on log10(ms).
5. **advisor**: rules on top of the plan: full scans, leading wildcard, function on an indexed column, correlated subqueries, temp b-trees, and which missing index would help.

## results

Full table in `results/evaluation.md`.

| | rank corr | typical error | slow-query ROC-AUC |
|---|---|---|---|
| query shapes seen in training | 0.97 | 1.1x | 0.98 |
| **new** query shapes (whole templates held out) | 0.78 | 1.9x | 0.83 |
| plan cost estimate alone, no ML | 0.76 | - | 0.81 |

![pred vs actual](results/pred_vs_actual.png)

The honest takeaway: for query shapes it has seen (which in a real company is most of the workload, the same dashboards run every day) it's really accurate. For completely new shapes it's only a bit better than the hand-made cost estimate. Trees can't extrapolate to plan patterns they never saw, so the cost estimate is doing most of the work there.

### do the index suggestions actually help?

I applied every suggested index on a copy of the db and re-timed the queries:

| template | index | before | after |
|---|---|---|---|
| product_buyers | order_items(product_id) | 709 ms | 1.1 ms (**622x**) |
| items_by_product | order_items(product_id) | 27 ms | 0.2 ms (137x) |
| status_filter | orders(status) | 14 ms | 1.3 ms (11x) |
| city_revenue | orders(order_date) | 272 ms | 271 ms (nothing) |
| status_and_date | orders(order_date) | 15 ms | **62 ms (4x slower!)** |

The last row was the most interesting part of the project. Adding the "obvious" index made that query 4x slower, because the planner switched to the new date index and then had to look up tons of rows. So suggestions need to be tested before you trust them. Next step would be using the model itself to score "query + proposed index" before recommending it.

## run

```
pip install -r requirements.txt
python -m qlp "SELECT COUNT(*) FROM orders WHERE strftime('%Y', order_date) = '2024'" --run
python scripts/evaluate.py      # retrains, re-tests the index advice (~2 min)
python -m unittest discover tests
```

The db (~50MB) isn't in the repo, it gets built the first time you run anything (a few seconds, same seed every time). `data/workload.csv` has my timings. If you want timings for your own machine, delete it and run `python scripts/collect.py` (~2 min).

## limits
- sqlite only, single machine. A real warehouse (Snowflake, BigQuery) has a totally different planner and cost, so you'd retrain on its query history, but the approach is the same.
- 30 templates is not a lot of variety, which is part of why new shapes are hard.
- timings are from one machine, so absolute ms won't match yours, though the ranking should.

## paper

wrote up the method and results as a short paper: [docs/paper.pdf](docs/paper.pdf)
