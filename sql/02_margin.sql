-- 02_margin.sql : contribution margin for every order since launch
-- Run from the repo root with: python run_margin.py  (after run_clean.py)

-- STEP 0. Load costs and stores.
CREATE OR REPLACE TABLE costs AS
SELECT gross_margin_on_goods                    AS goods_margin,
       packaging_cost_per_order                 AS packaging_cost,
       night_store_cost_per_store_per_night_inr AS store_night_cost
FROM read_json('data/raw/cost_sheet.json');

CREATE OR REPLACE TABLE rider_cost AS
SELECT hour AS order_hour, rider_cost_per_order AS rider_cost
FROM read_csv('data/raw/cost_rider_by_hour.csv', header = true);

CREATE OR REPLACE TABLE stores AS
SELECT * FROM read_csv('data/raw/stores.csv', header = true);

-- STEP 1. Margin per order BEFORE the night store cost.
CREATE OR REPLACE TABLE order_margin AS
SELECT
    o.*,
    CASE WHEN order_hour < 4  THEN '00-04 Night'
         WHEN order_hour < 8  THEN '04-08 Early morning'
         WHEN order_hour < 12 THEN '08-12 Morning'
         WHEN order_hour < 16 THEN '12-16 Afternoon'
         WHEN order_hour < 20 THEN '16-20 Evening'
         ELSE                      '20-24 Late evening' END      AS hour_band,
    c.goods_margin * (o.gmv - o.discount) + o.delivery_fee       AS net_revenue,
    r.rider_cost,
    c.packaging_cost,
    c.goods_margin * (o.gmv - o.discount) + o.delivery_fee
        - r.rider_cost - c.packaging_cost                        AS margin_before_store
FROM clean_orders o
JOIN rider_cost r USING (order_hour)
CROSS JOIN costs c
WHERE o.since_launch;

-- STEP 2. One row per night store per night, INCLUDING nights with no orders.
-- The store is paid for whether or not anyone orders.
CREATE OR REPLACE TABLE store_nights AS
WITH nights AS (
    SELECT CAST(d AS DATE) AS order_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) t(d)
),
night_orders AS (
    SELECT store_id, order_date, count(*) AS orders, sum(margin_before_store) AS margin_before_store
    FROM order_margin WHERE is_night GROUP BY ALL
)
SELECT s.store_id, s.city, n.order_date,
       coalesce(x.orders, 0)              AS orders,
       coalesce(x.margin_before_store, 0) AS margin_before_store,
       c.store_night_cost
FROM stores s
CROSS JOIN nights n
CROSS JOIN costs c
LEFT JOIN night_orders x USING (store_id, order_date)
WHERE s.night_enabled;

-- STEP 3. Margin by city and hour band (M2).
CREATE OR REPLACE TABLE margin_city_band AS
WITH o AS (
    SELECT city, hour_band, count(*) AS orders, sum(gmv) AS gmv, sum(net_revenue) AS net_revenue,
           sum(rider_cost) AS rider, sum(packaging_cost) AS packaging,
           sum(refund_amount) AS refunds
    FROM order_margin GROUP BY ALL
),
s AS (SELECT city, '00-04 Night' AS hour_band, sum(store_night_cost) AS store_cost
      FROM store_nights GROUP BY ALL)
SELECT o.*, coalesce(s.store_cost, 0) AS store_cost,
       net_revenue - rider - packaging - coalesce(s.store_cost, 0) AS contribution
FROM o LEFT JOIN s USING (city, hour_band);

COPY order_margin     TO 'data/clean/order_margin.parquet' (FORMAT parquet);
COPY store_nights     TO 'data/clean/store_nights.parquet' (FORMAT parquet);
COPY margin_city_band TO 'data/clean/margin_city_band.csv' (HEADER);