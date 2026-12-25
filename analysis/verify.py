"""Independent check: recomputes the 12 answers in plain pandas from the raw CSV (no shared code with the SQL)."""
import json, gzip, numpy as np, pandas as pd
o=pd.read_csv("data/raw/orders.csv.gz",dtype={"created_at":str}); raw=len(o)
utc=o.created_at.str.endswith("Z"); dup=o.order_id.duplicated().sum()
ts=pd.to_datetime(o.created_at.str.rstrip("Z").str.replace("T"," ")); o["ts"]=ts.where(~utc,ts+pd.Timedelta("5h30min"))
o=o.drop_duplicates("order_id"); o=o[~o.is_test]
st=pd.read_csv("data/raw/stores.csv").set_index("store_id"); o["city"]=o.store_id.map(st.city)   # city from store, not from the messy text
rf=o[o.status=="REFUNDED"]; rf=pd.Series(-rf.gmv.values,index=rf.order_id.str[:-2])
d=o[o.status=="DELIVERED"].copy(); d["ref"]=d.order_id.map(rf).fillna(0); d["night"]=d.ts.dt.hour<4
rc=pd.read_csv("data/raw/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order
d["cm"]=.22*(d.gmv-d.discount)+d.delivery_fee-d.ts.dt.hour.map(rc)-7
p=d[d.ts>="2026-09-28"]; n=p[p.night]; y=p[~p.night]; nights=56; stores=st[st.night_enabled]
e=pd.read_csv("data/raw/experiment_assignment.csv"); g=e.set_index("customer_id").experiment_group
r=n.customer_id.map(g).value_counts()/e.experiment_group.value_counts(); vc=n.customer_id.value_counts()
net=(p.gmv-p.ref).groupby(p.city).sum().sort_values(ascending=False)
c7=((n.groupby("city").cm.sum()-stores.groupby("city").size()*nights*2300)/n.groupby("city").size())
mine={"Q1":[len(d)],"Q2":net.round(2).tolist(),"Q3":[round(100*len(n)/len(p),2)],"Q4":[round(n.gmv.mean(),2),round(y.gmv.mean(),2)],
 "Q5":[round(100*(x.delivered_minutes<=x.promised_minutes).mean(),2) for x in (n,y)],"Q6":[round((n.cm.sum()-len(stores)*nights*2300)/len(n),2),round(y.cm.mean(),2)],
 "Q7":c7.sort_values().round(2).tolist(),"Q8":[round(100*(vc>=2).mean(),2)],"Q9":[round(100*x.ref.sum()/x.gmv.sum(),2) for x in (n,y)],"Q10":[int(dup)],"Q11":[int(utc.sum())],
 "Q12":[round(r["free_delivery"],4),round(r["control"],4),round(100*(r["free_delivery"]/r["control"]-1),2)]}
key={"Q1":["delivered_orders"],"Q2":["net_gmv"],"Q3":["night_share_pct"],"Q4":["aov"],"Q5":["on_time_pct"],"Q6":["cm_per_order"],"Q7":["cm_per_night_order"],"Q8":["repeat_rate_pct"],"Q9":["refund_rate_pct"],"Q10":["duplicate_rows_removed"],"Q11":["utc_rows"],"Q12":["free_per_user","control_per_user","lift_pct"]}
A=json.load(open("outputs/answers.json")); bad=0
for q,v in mine.items():
    s=[row[k] for row in A[q]["rows"] for k in key[q]]; ok=np.allclose(s,v,atol=.011); bad+=not ok
    print(q,"MATCH" if ok else "MISMATCH",s,v)
raise SystemExit(bad)
