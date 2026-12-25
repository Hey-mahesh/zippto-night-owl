-- M2. Delivered-order fact table with the full margin build-up.
-- net revenue = 22% x (GMV - discount) + delivery fee
-- contribution = net revenue - rider cost(hour) - packaging - share of that store-night's Rs 2,300
CREATE OR REPLACE TABLE fact_orders AS
WITH base AS (
  SELECT o.order_id, o.customer_id, o.store_id, o.city, o.ts_ist, CAST(o.ts_ist AS DATE) AS order_date,
    hour(o.ts_ist) AS hr, hour(o.ts_ist) < 4 AS is_night,
    o.ts_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
    datediff('day', DATE '2026-08-03', CAST(o.ts_ist AS DATE)) // 7 + 1 AS week_no,
    a.experiment_group, o.gmv, o.discount, o.delivery_fee, o.promo_code,
    o.promised_minutes, o.delivered_minutes, o.delivered_minutes <= o.promised_minutes AS on_time,
    coalesce(r.refund_amt,0) AS refund_amt,
    c.gross_margin_on_goods*(o.gmv-o.discount) + o.delivery_fee AS net_revenue,
    rc.rider_cost_per_order AS rider_cost, c.packaging_cost_per_order AS packaging_cost,
    c.night_store_cost_per_store_per_night_inr AS store_night_cost
  FROM clean_events o
  JOIN rider_cost rc ON rc.hour = hour(o.ts_ist)
  JOIN assignment a USING (customer_id)
  CROSS JOIN cost_sheet c
  LEFT JOIN refunds r USING (order_id)
  WHERE o.status='DELIVERED')
SELECT * EXCLUDE (store_night_cost),
  CASE WHEN hr=0 THEN '00-01' WHEN hr=1 THEN '01-02' WHEN hr=2 THEN '02-03' WHEN hr=3 THEN '03-04'
       WHEN hr<11 THEN '06-11' WHEN hr<16 THEN '11-16' WHEN hr<20 THEN '16-20' ELSE '20-24' END AS hour_band,
  CASE WHEN is_night AND since_launch
       THEN store_night_cost / count(*) OVER (PARTITION BY store_id, order_date, is_night) ELSE 0 END AS store_cost,
  net_revenue - rider_cost - packaging_cost AS cm_before_store,
  net_revenue - rider_cost - packaging_cost
   - CASE WHEN is_night AND since_launch
       THEN store_night_cost / count(*) OVER (PARTITION BY store_id, order_date, is_night) ELSE 0 END AS cm
FROM base;

-- Store-night grid: every night-enabled store x every night since launch, orders or not.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, CAST(d AS DATE) AS night, c.night_store_cost_per_store_per_night_inr AS store_cost,
       coalesce(f.n,0) AS orders, coalesce(f.cm,0) AS cm_before_store
FROM stores s CROSS JOIN generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) g(d)
CROSS JOIN cost_sheet c
LEFT JOIN (SELECT store_id, order_date, count(*) n, sum(cm_before_store) cm FROM fact_orders
           WHERE is_night AND since_launch GROUP BY ALL) f ON f.store_id=s.store_id AND f.order_date=CAST(d AS DATE)
WHERE s.night_enabled;
