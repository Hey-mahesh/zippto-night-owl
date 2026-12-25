-- M1. Raw -> clean. One row per real event, IST timestamps, canonical city, refunds linked to parent.
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('data/raw/orders.csv.gz', types={'created_at':'VARCHAR'});
CREATE OR REPLACE TABLE customers AS SELECT * FROM read_csv('data/raw/customers.csv');
CREATE OR REPLACE TABLE stores    AS SELECT * FROM read_csv('data/raw/stores.csv');
CREATE OR REPLACE TABLE rider_cost AS SELECT * FROM read_csv('data/raw/cost_rider_by_hour.csv');
CREATE OR REPLACE TABLE cost_sheet AS SELECT * FROM read_json('data/raw/cost_sheet.json');
CREATE OR REPLACE TABLE assignment AS SELECT * FROM read_csv('data/raw/experiment_assignment.csv');

-- 1. Timestamps: a trailing Z means UTC -> add 5h30m. Everything else is already IST.
-- 2. City: map 9 spellings to 4 names.
CREATE OR REPLACE TABLE std_orders AS
SELECT * EXCLUDE (city),
  CASE WHEN created_at LIKE '%Z'
       THEN strptime(created_at,'%Y-%m-%dT%H:%M:%SZ') + INTERVAL 330 MINUTE
       ELSE strptime(created_at,'%Y-%m-%d %H:%M:%S') END AS ts_ist,
  CASE lower(trim(city))
       WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
       WHEN 'mumbai' THEN 'Mumbai' WHEN 'bombay' THEN 'Mumbai'
       WHEN 'gurugram' THEN 'Gurugram' WHEN 'gurgaon' THEN 'Gurugram'
       WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd' THEN 'Hyderabad' END AS city
FROM raw_orders;

-- 3. Duplicates: keep one row per order_id. 4. Test orders: drop.
CREATE OR REPLACE TABLE dedup_orders AS
SELECT * FROM std_orders
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY source_system, created_at) = 1;
CREATE OR REPLACE TABLE clean_events AS SELECT * FROM dedup_orders WHERE NOT is_test;

-- 5. Refunds: the refund row is stamped 6h after the order, so take day/night from the PARENT order.
CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id,'-R$','') AS order_id, -gmv AS refund_amt, ts_ist AS refund_ts
FROM clean_events WHERE status='REFUNDED';
