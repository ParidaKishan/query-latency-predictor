# results

1022 queries from 30 templates, timed on a ~50MB sqlite db. latency from 0.00 to 960 ms. slow = over 50 ms (25% of queries).

| | rank corr (spearman) | typical error | slow-query ROC-AUC | slow-query PR-AUC |
|---|---|---|---|---|
| model, query shapes seen in training (5-fold) | 0.971 | 1.1x | 0.977 | 0.950 |
| model, NEW query shapes (templates held out) | 0.779 | 1.9x | 0.828 | 0.510 |
| baseline: plan cost estimate only (no ML) | 0.761 | - | 0.812 | 0.522 |

typical error = median of predicted/actual (or actual/predicted). 1.4x means usually within 40%.

## index suggestions, tested

applied each suggested index on a copy of the db and re-timed 5 queries of that template.

| template | suggested index | before (ms) | after (ms) | speedup |
|---|---|---|---|---|
| product_buyers | order_items(product_id) | 708.96 | 1.14 | 622.3x |
| items_by_product | order_items(product_id) | 27.10 | 0.20 | 136.7x |
| city_customers | customers(city) | 0.68 | 0.05 | 12.6x |
| status_filter | orders(status) | 14.36 | 1.28 | 11.2x |
| signup_range | customers(signup_date) | 0.67 | 0.15 | 4.4x |
| in_subquery | customers(city) | 2.69 | 1.84 | 1.5x |
| date_range | orders(order_date) | 16.95 | 11.92 | 1.4x |
| customers_no_orders | customers(city) | 3.10 | 2.25 | 1.4x |
| status_and_date | orders(status) | 15.38 | 12.96 | 1.2x |
| exists_returned | customers(city) | 10.83 | 9.84 | 1.1x |
| orders_of_city_customers | customers(city) | 0.07 | 0.06 | 1.1x |
| exists_returned | orders(status) | 12.75 | 12.45 | 1.0x |
| correlated_last_order | customers(city) | 0.64 | 0.63 | 1.0x |
| city_revenue | orders(order_date) | 272.48 | 271.35 | 1.0x |
| expensive_products_sold | products(price) | 48.59 | 49.27 | 1.0x |
| big_orders_items | orders(total) | 0.15 | 0.21 | 0.7x |
| status_and_date | orders(order_date) | 14.92 | 62.26 | 0.2x |
