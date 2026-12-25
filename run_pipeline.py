"""Runs the SQL files in order and writes outputs/ and data/processed/. Usage: python run_pipeline.py"""
import json, re, pathlib, duckdb
con = duckdb.connect()
for f in ("sql/01_clean.sql", "sql/02_unit_economics.sql"):
    con.execute(pathlib.Path(f).read_text())
one = lambda s: con.execute(s).fetchall()[0][0]

# M1 before / after
dq = [
 ("Raw rows", one("select count(*) from raw_orders"), ""),
 ("UTC timestamps converted to IST", one("select count(*) from raw_orders where created_at like '%Z'"), "converted"),
 ("Non-standard city spellings fixed", one("select count(*) from raw_orders where city not in ('Bengaluru','Mumbai','Gurugram','Hyderabad')"), "mapped"),
 ("Duplicate rows removed", one("select count(*)-count(distinct order_id) from raw_orders"), "removed"),
 ("  of which exact copies", one("select count(*)-(select count(*) from (select distinct * from raw_orders)) from raw_orders"), ""),
 ("  of which same order in UTC and IST", one("select count(*) from (select order_id from raw_orders group by 1 having count(distinct source_system)>1)"), ""),
 ("Rows after de-duplication", one("select count(*) from dedup_orders"), ""),
 ("Test orders removed (raw rows)", one("select count(*) from raw_orders where is_test"), ""),
 ("Test orders removed (after de-dup)", one("select count(*) from dedup_orders where is_test"), "removed"),
 ("Clean event rows", one("select count(*) from clean_events"), ""),
 ("Refund rows split out", one("select count(*) from refunds"), "linked to parent"),
 ("Refunds of night orders", one("select count(*) from fact_orders where refund_amt>0 and is_night"), ""),
 ("Refund rows that look like night by own timestamp", one("select count(*) from refunds where hour(refund_ts)<4"), ""),
 ("Cancelled rows excluded", one("select count(*) from clean_events where status='CANCELLED'"), "excluded"),
 ("Delivered orders", one("select count(*) from fact_orders"), ""),
 ("Night orders if UTC were NOT converted", one("""select count(*) from clean_events where status='DELIVERED' and
    hour(case when created_at like '%Z' then strptime(created_at,'%Y-%m-%dT%H:%M:%SZ') else ts_ist end)<4"""), ""),
 ("Night orders (correct)", one("select count(*) from fact_orders where is_night"), ""),
]
import pandas as pd
pd.DataFrame(dq, columns=["check","rows","action"]).to_csv("outputs/data_quality.csv", index=False)

# M3 answers
txt = pathlib.Path("sql/03_questions.sql").read_text()
parts = re.split(r"^-- Q(\d+)\s*$", txt, flags=re.M)[1:]
ans = {}
for n, q in zip(parts[::2], parts[1::2]):
    ans["Q"+n] = {"sql": q.strip(), "rows": con.sql(q).df().to_dict("records")}
json.dump(ans, open("outputs/answers.json","w"), indent=1, default=str)

# M2 tables
base = """count(*) orders, avg(gmv) gmv, avg(discount) discount, avg(delivery_fee) fee, avg(net_revenue) net_revenue,
 avg(rider_cost) rider, avg(packaging_cost) packaging, avg(cm_before_store) cm_before_store, avg(store_cost) store_cost, avg(cm) cm"""
for name, dims in {"cm_day_night":"is_night","cm_band":"hour_band","cm_city":"city,is_night","cm_city_band":"city,hour_band",
                   "cm_store_night":"city,store_id","cm_group_night":"experiment_group"}.items():
    w = " and is_night" if name in ("cm_store_night","cm_group_night") else ""
    con.sql(f"select {dims}, {base} from fact_orders where since_launch{w} group by {dims} order by {dims}").df().round(6).to_csv(f"outputs/{name}.csv", index=False)
con.sql("copy (select * from fact_orders order by order_date, store_id) to 'data/processed/fact_orders.parquet' (format parquet, compression zstd)")
con.sql("copy (select a.*, c.city from assignment a join customers c using(customer_id)) to 'data/processed/assignment.parquet' (format parquet)")
con.sql("copy store_nights to 'data/processed/store_nights.parquet' (format parquet)")
if __name__ == "__main__":
    print(pd.DataFrame(dq).to_string())
    for k,v in ans.items(): print(k, v["rows"])
