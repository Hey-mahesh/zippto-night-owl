-- M3. One query per question. "-- Qn" markers are read by run_pipeline.py.
-- Q1
SELECT count(*) AS delivered_orders FROM fact_orders;
-- Q2
SELECT rank() OVER (ORDER BY sum(gmv-refund_amt) DESC) AS rnk, city,
       round(sum(gmv),2) AS gmv, round(sum(refund_amt),2) AS refunds, round(sum(gmv-refund_amt),2) AS net_gmv
FROM fact_orders WHERE since_launch GROUP BY city ORDER BY rnk;
-- Q3
SELECT count(*) FILTER (is_night) AS night_orders, count(*) AS all_orders,
       round(100.0*count(*) FILTER (is_night)/count(*),2) AS night_share_pct
FROM fact_orders WHERE since_launch;
-- Q4
SELECT if(is_night,'night','day') AS period, round(avg(gmv),2) AS aov
FROM fact_orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q5
SELECT if(is_night,'night','day') AS period, round(100*avg(on_time::INT),2) AS on_time_pct
FROM fact_orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q6
WITH fixed AS (SELECT sum(store_cost) AS cost FROM store_nights)
SELECT if(is_night,'night','day') AS period, count(*) AS orders,
       round(avg(cm_before_store),2) AS cm_before_store,
       round((sum(cm_before_store) - if(is_night,(SELECT cost FROM fixed),0))/count(*),2) AS cm_per_order
FROM fact_orders WHERE since_launch GROUP BY is_night ORDER BY 1 DESC;
-- Q7
SELECT city, sum(orders)::INT AS night_orders, round(sum(orders)/count(*),1) AS orders_per_store_night,
       round((sum(cm_before_store)-sum(store_cost))/sum(orders),2) AS cm_per_night_order
FROM store_nights GROUP BY city ORDER BY cm_per_night_order;
-- Q8
SELECT count(*) AS night_customers, count(*) FILTER (n>=2) AS repeat_customers,
       round(100.0*count(*) FILTER (n>=2)/count(*),2) AS repeat_rate_pct
FROM (SELECT customer_id, count(*) n FROM fact_orders WHERE since_launch AND is_night GROUP BY 1);
-- Q9
SELECT if(is_night,'night','day') AS period, round(sum(refund_amt),2) AS refunded,
       round(100*sum(refund_amt)/sum(gmv),2) AS refund_rate_pct
FROM fact_orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q10
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;
-- Q11
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';
-- Q12
WITH g AS (SELECT a.experiment_group AS grp, count(DISTINCT a.customer_id) AS users, count(f.order_id) AS night_orders
  FROM assignment a LEFT JOIN fact_orders f ON f.customer_id=a.customer_id AND f.since_launch AND f.is_night GROUP BY 1)
SELECT t.night_orders AS free_orders, t.users AS free_users, round(t.night_orders/t.users,4) AS free_per_user,
       c.night_orders AS control_orders, c.users AS control_users, round(c.night_orders/c.users,4) AS control_per_user,
       round(100*((t.night_orders/t.users)/(c.night_orders/c.users)-1),2) AS lift_pct
FROM g t, g c WHERE t.grp='free_delivery' AND c.grp='control';
