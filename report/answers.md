# The 12 questions: answers and queries

Night = 00:00 to 04:00 IST. Since launch = on or after 28 September 2026, 00:00 IST.

## Q1. Delivered orders after cleaning (all 16 weeks)

| delivered_orders |
|---|
| 316,981 |

```sql
SELECT count(*) AS delivered_orders
FROM clean_orders;
```

## Q2. Net GMV by city since launch, ranked

| city_rank | city | net_gmv |
|---|---|---|
| 1 | Bengaluru | 32,123,771.74 |
| 2 | Mumbai | 29,164,027.49 |
| 3 | Gurugram | 17,017,372.66 |
| 4 | Hyderabad | 16,815,852.52 |

```sql
SELECT rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS city_rank,
       city,
       round(sum(gmv - refund_amount), 2) AS net_gmv
FROM clean_orders
WHERE since_launch
GROUP BY city
ORDER BY city_rank;
```

## Q3. Share of orders since launch that are night orders (%)

| night_share_pct |
|---|
| 16.89 |

```sql
SELECT round(100.0 * count(*) FILTER (WHERE is_night) / count(*), 2) AS night_share_pct
FROM clean_orders
WHERE since_launch;
```
run_questions.py
## Q4. Average order value (GMV), night and day, since launch

| period | aov |
|---|---|
| Night | 475.08 |
| Day | 575.3 |

```sql
SELECT if(is_night, 'Night', 'Day') AS period,
       round(avg(gmv), 2) AS aov
FROM clean_orders
WHERE since_launch
GROUP BY period
ORDER BY period DESC;
```

## Q5. On-time %, night and day, since launch

| period | on_time_pct |
|---|---|
| Night | 80.31 |
| Day | 66.58 |

```sql
SELECT if(is_night, 'Night', 'Day') AS period,
       round(100.0 * count(*) FILTER (WHERE on_time) / count(*), 2) AS on_time_pct
FROM clean_orders
WHERE since_launch
GROUP BY period
ORDER BY period DESC;
```

## Q6. Contribution margin per order, night and day, since launch

| period | margin_per_order |
|---|---|
| Night | -21.52 |
| Day | 97.17 |

```sql
SELECT if(hour_band = '00-04 Night', 'Night', 'Day') AS period,
       round(sum(contribution) / sum(orders), 2) AS margin_per_order
FROM margin_city_band
GROUP BY period
ORDER BY period DESC;
```

## Q7. City with the most negative contribution margin per night order

| city | margin_per_night_order |
|---|---|
| Hyderabad | -52.14 |

```sql
SELECT city,
       round(contribution / orders, 2) AS margin_per_night_order
FROM margin_city_band
WHERE hour_band = '00-04 Night'
ORDER BY contribution / orders
LIMIT 1;
```

## Q8. Night repeat rate (%)

| night_customers | repeat_customers | repeat_rate_pct |
|---|---|---|
| 8,968 | 7,687 | 85.72 |

```sql
WITH night_customers AS (
    SELECT customer_id, count(*) AS night_orders
    FROM clean_orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT count(*) AS night_customers,
       count(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
       round(100.0 * count(*) FILTER (WHERE night_orders >= 2) / count(*), 2) AS repeat_rate_pct
FROM night_customers;
```

## Q9. Refund rate (refunded GMV as % of GMV), night and day, since launch

| period | refund_rate_pct |
|---|---|
| Night | 2.72 |
| Day | 1.81 |

```sql
SELECT if(is_night, 'Night', 'Day') AS period,
       round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct
FROM clean_orders
WHERE since_launch
GROUP BY period
ORDER BY period DESC;
```

## Q10. Duplicate order rows removed

| duplicate_rows_removed | of_which_orders | of_which_refunds |
|---|---|---|
| 3,702 | 3,579 | 123 |

```sql
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed,
       count(*) FILTER (WHERE status <> 'REFUNDED')
           - count(DISTINCT order_id) FILTER (WHERE status <> 'REFUNDED') AS of_which_orders,
       count(*) FILTER (WHERE status = 'REFUNDED')
           - count(DISTINCT order_id) FILTER (WHERE status = 'REFUNDED') AS of_which_refunds
FROM raw_orders;
```

## Q11. Raw rows with timestamps in UTC

| utc_rows |
|---|
| 102,224 |

```sql
SELECT count(*) AS utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
```

## Q12. Night orders per assigned user by experiment group, and % lift

| free_delivery_per_user | control_per_user | lift_pct |
|---|---|---|
| 0.7467 | 0.6501 | 14.85 |

```sql
WITH night_orders AS (
    SELECT customer_id, count(*) AS n
    FROM clean_orders
    WHERE since_launch AND is_night
    GROUP BY customer_id
),
per_group AS (
    -- LEFT JOIN keeps assigned users who never ordered at night (they count as 0)
    SELECT e.experiment_group,
           count(*) AS assigned_users,
           sum(coalesce(o.n, 0)) AS night_orders
    FROM read_csv('data/raw/experiment_assignment.csv', header = true) e
    LEFT JOIN night_orders o USING (customer_id)
    GROUP BY e.experiment_group
),
rates AS (
    SELECT max(night_orders / assigned_users) FILTER (WHERE experiment_group = 'free_delivery') AS free_delivery,
           max(night_orders / assigned_users) FILTER (WHERE experiment_group = 'control') AS control
    FROM per_group
)
SELECT round(free_delivery, 4) AS free_delivery_per_user,
       round(control, 4) AS control_per_user,
       round(100.0 * (free_delivery / control - 1), 2) AS lift_pct
FROM rates;
```
