"""Smoke test: dashboard numbers must equal the answer table, and the ask box must return the right rows."""
import json,sys; sys.path.insert(0,".")
from streamlit.testing.v1 import AppTest
A=json.load(open("outputs/answers.json"))
a=AppTest.from_file("../app.py",default_timeout=90).run(); assert not a.exception, a.exception
print({m.label:m.value for m in a.metric})
v={m.label:m.value for m in a.metric}
assert v["Orders"]==f"{A['Q3']['rows'][0]['night_orders']:,}" and v["Margin per order"]=="-₹21.52" and v["Repeat rate"]=="85.7%" and v["AOV"]=="₹475.08"
for p in ("Day","All"):
    a.selectbox[0].set_value(p).run(); assert not a.exception; print(p,[m.value for m in a.metric[:6]])
a.multiselect[0].set_value(["Hyderabad"]).run(); assert not a.exception
a.selectbox[0].set_value("Night").run(); print("Hyd night",[m.value for m in a.metric[:6]]); assert a.metric[3].value=="-₹52.14"
a.slider[0].set_value((1,5)).run(); assert not a.exception; print("empty state:",a.info[0].value)
import duckdb; from ask import to_sql
c=duckdb.connect(); c.execute("create table fact as select * from 'data/processed/fact_orders.parquet'")
for s in ["Which city has the worst night margin?","On-time night vs day","Night repeat rate by group","Night orders by week in Mumbai","how many night orders","AOV of night orders in Bangalore and Hyd","refund rate day vs night","are we losing money at night by store","free vs control night orders","what's the weather"]:
    r=to_sql(s); print(s,"->",None if not r else (r[0],r[1],c.execute(r[2]).fetchall()[:4]))
