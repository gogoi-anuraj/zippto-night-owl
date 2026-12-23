-- 04_experiment.sql : one row per ASSIGNED user (42,000), including those who never ordered
-- Run from the repo root with: python run_experiment.py  (after run_margin.py)

CREATE OR REPLACE TABLE experiment_users AS
WITH before_launch AS (
    SELECT customer_id, count(*) AS pre_orders, sum(gmv) AS pre_gmv
    FROM clean_orders WHERE NOT since_launch GROUP BY customer_id
),
after_launch AS (
    SELECT customer_id,
           count(*)                 FILTER (WHERE is_night)     AS night_orders,
           sum(gmv)                 FILTER (WHERE is_night)     AS night_gmv,
           sum(margin_before_store) FILTER (WHERE is_night)     AS night_margin,
           count(*)                 FILTER (WHERE NOT is_night) AS day_orders
    FROM order_margin GROUP BY customer_id
)
SELECT e.customer_id, e.experiment_group, c.city,
       date_diff('day', c.signup_date, DATE '2026-09-28') AS days_since_signup,
       coalesce(b.pre_orders, 0)   AS pre_orders,
       coalesce(b.pre_gmv, 0)      AS pre_gmv,
       coalesce(a.night_orders, 0) AS night_orders,
       coalesce(a.night_gmv, 0)    AS night_gmv,
       coalesce(a.night_margin, 0) AS night_margin,
       coalesce(a.day_orders, 0)   AS day_orders,
       CAST(coalesce(a.night_orders, 0) > 0 AS INT) AS converted
FROM read_csv('data/raw/experiment_assignment.csv', header = true) e
JOIN read_csv('data/raw/customers.csv', header = true) c USING (customer_id)
LEFT JOIN before_launch b USING (customer_id)
LEFT JOIN after_launch  a USING (customer_id);

-- Night orders per user per week since launch (week 1 = 28 Sep to 4 Oct)
CREATE OR REPLACE TABLE user_weeks AS
SELECT customer_id,
       date_diff('day', DATE '2026-09-28', order_date) // 7 + 1 AS week,
       count(*) AS night_orders
FROM order_margin WHERE is_night
GROUP BY ALL;

COPY experiment_users TO 'data/clean/experiment_users.parquet' (FORMAT parquet);