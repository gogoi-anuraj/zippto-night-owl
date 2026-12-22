-- 01_clean.sql : raw CSV -> clean delivered orders
-- Run from the repo root with: python run_clean.py

-- STEP 0. Load raw data. created_at stays as text so we can see its format.
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('data/raw/orders.csv', header = true,
                       types = {'created_at': 'VARCHAR'});

-- STEP 1. Standardise time zone and city. No rows are removed here.
CREATE OR REPLACE TABLE std_orders AS
SELECT
    * EXCLUDE (city, created_at),
    created_at AS created_at_raw,
    city       AS city_raw,
    -- Times ending in 'Z' are UTC. IST = UTC + 5 h 30 min.
    created_at LIKE '%Z' AS was_utc,
    CASE WHEN created_at LIKE '%Z'
         THEN CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)
              + INTERVAL 330 MINUTE
         ELSE CAST(created_at AS TIMESTAMP)
    END AS order_ts,
    -- trim() matters: some names have an invisible trailing space.
    CASE lower(trim(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr'       THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'
        WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'
        WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd'       THEN 'Hyderabad'
    END AS city            -- an unknown spelling becomes NULL, and a check catches it
FROM raw_orders;

-- STEP 2. Remove duplicates: keep one row per order_id.
CREATE OR REPLACE TABLE dedup_orders AS
SELECT * FROM std_orders
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY was_utc, city_raw) = 1;

-- STEP 3. Split refunds out. 'O0306630-R' refunds order 'O0306630'.
CREATE OR REPLACE TABLE refunds AS
SELECT replace(order_id, '-R', '') AS order_id,
       -gmv                        AS refund_amount,
       order_ts                    AS refund_ts
FROM dedup_orders
WHERE status = 'REFUNDED';

-- STEP 4. Keep real, delivered orders and attach any refund to its order.
CREATE OR REPLACE TABLE clean_orders AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.order_ts,
    CAST(o.order_ts AS DATE)                      AS order_date,
    hour(o.order_ts)                              AS order_hour,
    hour(o.order_ts) < 4                          AS is_night,
    o.order_ts >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
    o.gmv, o.discount, o.delivery_fee, o.promo_code,
    coalesce(r.refund_amount, 0)                  AS refund_amount,
    o.promised_minutes, o.delivered_minutes,
    o.delivered_minutes <= o.promised_minutes     AS on_time
FROM dedup_orders o
LEFT JOIN refunds r USING (order_id)
WHERE o.status = 'DELIVERED' AND NOT o.is_test;

-- STEP 5. Data quality log (M1).
CREATE OR REPLACE TABLE quality_log AS
WITH n AS (SELECT
    (SELECT count(*) FROM raw_orders)   AS raw_n,
    (SELECT count(*) FROM dedup_orders) AS dedup_n,
    (SELECT count(*) FROM refunds)      AS refund_n,
    (SELECT count(*) FROM dedup_orders WHERE is_test AND status <> 'REFUNDED') AS test_n,
    (SELECT count(*) FROM dedup_orders WHERE status = 'CANCELLED' AND NOT is_test) AS cancel_n,
    (SELECT count(*) FROM std_orders WHERE was_utc) AS utc_n,
    (SELECT count(*) FROM std_orders WHERE city_raw <> city) AS city_n)
SELECT 1 AS step, 'Timestamps in UTC' AS issue, utc_n AS rows_affected,
       'Added 5 h 30 min' AS fix, raw_n AS rows_before, raw_n AS rows_after FROM n
UNION ALL SELECT 2, 'City spellings', city_n, 'Trimmed and mapped to 4 names', raw_n, raw_n FROM n
UNION ALL SELECT 3, 'Duplicate rows', raw_n - dedup_n, 'Kept one row per order_id', raw_n, dedup_n FROM n
UNION ALL SELECT 4, 'Refunds as negative rows', refund_n, 'Moved to a column on the original order', dedup_n, dedup_n - refund_n FROM n
UNION ALL SELECT 5, 'Test orders', test_n, 'Removed', dedup_n - refund_n, dedup_n - refund_n - test_n FROM n
UNION ALL SELECT 6, 'Cancelled orders', cancel_n, 'Removed', dedup_n - refund_n - test_n, dedup_n - refund_n - test_n - cancel_n FROM n
ORDER BY step;

-- STEP 6. Save outputs for the dashboard and later steps.
COPY clean_orders TO 'data/clean/clean_orders.parquet' (FORMAT parquet);
COPY quality_log  TO 'data/clean/quality_log.csv' (HEADER);