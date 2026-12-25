import json, duckdb, pandas as pd, plotly.graph_objects as go, streamlit as st
from ask import to_sql
st.set_page_config(page_title="Zippto Night Owl", page_icon="🌙", layout="wide")
BLUE, ORANGE, INK, GRID = "#257de0", "#f47230", "#666666", "#e8e8e8"
CITIES = ["Bengaluru","Mumbai","Gurugram","Hyderabad"]
BANDS = ["00-01","01-02","02-03","03-04","06-11","11-16","16-20","20-24"]

@st.cache_resource
def db():
    c = duckdb.connect()
    c.execute("CREATE TABLE fact AS SELECT * FROM 'data/processed/fact_orders.parquet'")
    c.execute("CREATE TABLE assignment AS SELECT * FROM 'data/processed/assignment.parquet'")
    return c
@st.cache_data
def q(sql): return db().cursor().execute(sql).df()
def inlist(col, vals): return f"{col} IN (" + ",".join(f"'{v}'" for v in vals) + ")"
def rs(x): return "–" if pd.isna(x) else (f"-₹{-x:,.2f}" if x < 0 else f"₹{x:,.2f}")
def big(x): return "–" if pd.isna(x) else (f"₹{x/1e7:,.2f} cr" if abs(x)>=1e7 else f"₹{x/1e5:,.1f} lakh")
def style(f, title, y="", h=300):
    f.update_layout(title=dict(text=title,font=dict(size=15)), height=h, margin=dict(l=10,r=10,t=60,b=10), plot_bgcolor="white",
        legend=dict(orientation="h",y=1.02,yanchor="bottom",x=1,xanchor="right"), hovermode="x unified", font=dict(color=INK))
    f.update_xaxes(showgrid=False); f.update_yaxes(gridcolor=GRID, title=y, zerolinecolor="#999"); return f

st.title("Zippto Night Owl")
st.caption("Delivered orders, 3 Aug to 22 Nov 2026, times in IST. Night = 00:00 to 04:00. Night delivery launched 28 Sep (week 9).")
c1,c2,c3,c4,c5 = st.columns([1.1,1.6,1.8,1.3,1.4])
period = c1.selectbox("Day or night", ["Night","Day","All"])
city = c2.multiselect("City", CITIES, placeholder="All cities")
band = c3.multiselect("Hour band", BANDS, placeholder="All hours")
wk = c4.slider("Week", 1, 16, (9,16))
grp = c5.selectbox("Experiment group", ["All","free_delivery","control"])
W = [f"week_no BETWEEN {wk[0]} AND {wk[1]}"]
if period!="All": W.append("is_night" if period=="Night" else "NOT is_night")
if city: W.append(inlist("city",city))
if band: W.append(inlist("hour_band",band))
if grp!="All": W.append(f"experiment_group='{grp}'")
W = " AND ".join(W)
AGG = """count(*) AS orders, sum(gmv) AS gmv, avg(gmv) AS aov, avg(cm_before_store) AS cm_before_store, avg(cm) AS cm,
 100*avg(on_time::INT) AS on_time, 100*sum(refund_amt)/sum(gmv) AS refund_rate"""
k = q(f"SELECT {AGG} FROM fact WHERE {W}").iloc[0]
t1,t2,t3,t4 = st.tabs(["Overview","Drill-down","Experiment","Ask the data"])

with t1:
    if k.orders == 0:
        st.info("No orders match these filters. Night orders only exist from week 9, and day hour bands need Day or All.")
    else:
        rep = q(f"SELECT 100.0*count(*) FILTER (n>=2)/count(*) r FROM (SELECT customer_id,count(*) n FROM fact WHERE {W} GROUP BY 1)").r[0]
        m = st.columns(6)
        m[0].metric("Orders", f"{int(k.orders):,}"); m[1].metric("GMV", big(k.gmv)); m[2].metric("AOV", rs(k.aov))
        m[3].metric("Margin per order", rs(k.cm), help="After rider, packaging and night store cost")
        m[4].metric("Repeat rate", f"{rep:.1f}%", help="Customers with 2+ orders inside the current filters"); m[5].metric("On-time", f"{k.on_time:.1f}%")
        w = q(f"SELECT week_no, {AGG} FROM fact WHERE {W} GROUP BY 1 ORDER BY 1")
        a,b = st.columns(2)
        a.plotly_chart(style(go.Figure(go.Bar(x=w.week_no,y=w.orders,marker_color=BLUE,name="Orders")),"Orders by week"),width="stretch")
        b.plotly_chart(style(go.Figure(go.Scatter(x=w.week_no,y=w.cm.round(2),line=dict(color=BLUE,width=2),mode="lines+markers",name="Margin")),"Margin per order by week","₹"),width="stretch")
        h = q(f"SELECT hour_band, {AGG} FROM fact WHERE {W} GROUP BY 1 ORDER BY 1"); c = q(f"SELECT city, {AGG} FROM fact WHERE {W} GROUP BY 1 ORDER BY cm DESC")
        for col,df,x,t in ((a,c,"city","city"),(b,h,"hour_band","hour band")):
            f = go.Figure([go.Bar(x=df[x],y=df.cm_before_store.round(2),name="Before store cost",marker_color=BLUE),go.Bar(x=df[x],y=df.cm.round(2),name="After store cost",marker_color=ORANGE)])
            f.update_xaxes(type="category"); col.plotly_chart(style(f,f"Margin per order by {t}","₹"),width="stretch")
        b1 = q(f"SELECT avg(gmv) gmv, avg(discount) d, avg(net_revenue) nr, avg(delivery_fee) fee, avg(rider_cost) r, avg(packaging_cost) p, avg(store_cost) s, avg(cm) cm FROM fact WHERE {W}").iloc[0]
        f = go.Figure(go.Waterfall(x=["22% of net goods value","Delivery fee","Rider","Packaging","Night store","Margin"],measure=["relative"]*5+["total"],
            y=[b1.nr-b1.fee,b1.fee,-b1.r,-b1.p,-b1.s,b1.cm],text=[f"{v:,.1f}" for v in (b1.nr-b1.fee,b1.fee,-b1.r,-b1.p,-b1.s,b1.cm)],textposition="outside",
            increasing_marker_color=BLUE,decreasing_marker_color=ORANGE,totals_marker_color="#555",connector_line_color=GRID))
        st.plotly_chart(style(f,"Where each order's money goes (₹ per order)","₹",360),width="stretch")
        st.caption("The ₹2,300 night store cost is shared across all of that store-night's orders, so filtered views still add up to the total.")

with t2:
    st.write("Pick a row to go deeper: city, then store, then individual orders.")
    cfg = {"orders":st.column_config.NumberColumn("Orders",format="localized"),"gmv":st.column_config.NumberColumn("GMV ₹",format="localized"),
      "aov":st.column_config.NumberColumn("AOV ₹",format="%.2f"),"cm_before_store":st.column_config.NumberColumn("Margin before store ₹",format="%.2f"),
      "cm":st.column_config.NumberColumn("Margin per order ₹",format="%.2f"),"on_time":st.column_config.NumberColumn("On-time %",format="%.1f"),"refund_rate":st.column_config.NumberColumn("Refund %",format="%.2f")}
    d = q(f"SELECT city, {AGG} FROM fact WHERE {W} GROUP BY 1 ORDER BY cm DESC")
    s = st.dataframe(d,hide_index=True,width="stretch",on_select="rerun",selection_mode="single-row",column_config=cfg,key="cities")
    if s.selection.rows and s.selection.rows[0] < len(d):
        ct = d.city[s.selection.rows[0]]; st.subheader(ct)
        d2 = q(f"SELECT store_id, {AGG} FROM fact WHERE {W} AND city='{ct}' GROUP BY 1 ORDER BY cm DESC")
        s2 = st.dataframe(d2,hide_index=True,width="stretch",on_select="rerun",selection_mode="single-row",column_config=cfg,key=f"stores_{ct}")
        if s2.selection.rows and s2.selection.rows[0] < len(d2):
            sid = d2.store_id[s2.selection.rows[0]]; st.subheader(f"{sid}: latest 500 orders")
            st.dataframe(q(f"SELECT order_id, ts_ist, customer_id, gmv, discount, delivery_fee, delivered_minutes, promised_minutes, refund_amt, round(cm,2) AS margin FROM fact WHERE {W} AND store_id='{sid}' ORDER BY ts_ist DESC LIMIT 500"),hide_index=True,width="stretch")

with t3:
    st.caption("Uses the City filter only. Every assigned customer counts, whether or not they ordered.")
    cw = f"WHERE {inlist('city',city)}" if city else ""
    fw = f"AND {inlist('city',city)}" if city else ""
    n = q(f"SELECT experiment_group g, count(*) n FROM assignment {cw} GROUP BY 1").set_index("g").n
    e = q(f"SELECT week_no-8 AS week, experiment_group g, count(*) orders, sum(cm_before_store) cm FROM fact WHERE since_launch AND is_night {fw} GROUP BY ALL")
    p = e.pivot(index="week",columns="g",values="orders").sort_index()/n
    tot = e.groupby("g")[["orders","cm"]].sum().div(n,axis=0)
    m = st.columns(4)
    m[0].metric("Night orders per user, free", f"{tot.orders['free_delivery']:.4f}"); m[1].metric("Night orders per user, control", f"{tot.orders['control']:.4f}")
    m[2].metric("Average lift, 8 weeks", f"{100*(tot.orders['free_delivery']/tot.orders['control']-1):+.1f}%")
    m[3].metric("Night margin per user, free minus control", rs(tot.cm['free_delivery']-tot.cm['control']), help="Before store cost, which is the same for both groups")
    a,b = st.columns(2)
    f = go.Figure([go.Scatter(x=p.index,y=p[g].round(4),name=l,mode="lines+markers",line=dict(color=c,width=2)) for g,l,c in (("free_delivery","Free delivery",BLUE),("control","Control (₹25)",ORANGE))])
    f.update_yaxes(rangemode="tozero"); a.plotly_chart(style(f,"Night orders per assigned user, by week since launch"),width="stretch")
    l = (100*(p.free_delivery/p.control-1)).round(1)
    if not city:
        ci = pd.read_csv("outputs/exp_weekly.csv"); err = dict(type="data",array=ci.lift_hi-ci.lift,arrayminus=ci.lift-ci.lift_lo,color=INK,thickness=1)
    else: err = None
    b.plotly_chart(style(go.Figure(go.Scatter(x=l.index,y=l,mode="lines+markers",line=dict(color=BLUE,width=2),error_y=err,name="Lift %")),"Lift by week, % (bars show 95% CI for all cities)","%"),width="stretch")
    st.info("The average hides a fade: the lift was about 37% in week 1 and about 0% in week 8. Decide on the latest weeks, not the average." if not city else "City-level weekly lifts are noisy. Read the trend, not single weeks.")

with t4:
    st.write("Ask about orders, GMV, AOV, margin, on-time, refunds or repeat rate, by city, store, hour band, week or group.")
    ex = ["Which city has the worst night margin?","On-time night vs day","Night repeat rate by group","Night orders by week in Mumbai"]
    pick = st.pills("Examples", ex); text = st.chat_input("Ask a question about the data") or pick
    if text:
        st.chat_message("user").write(text); r = to_sql(text)
        with st.chat_message("assistant"):
            if not r: st.write("I couldn't match that to a metric I know. Try naming one, such as margin, orders, AOV, on-time, refunds or repeat rate.")
            else:
                lab,dim,sql = r; df = q(sql)
                if dim is None: st.metric(lab, f"{df.value[0]:,.2f}".rstrip("0").rstrip("."))
                else: st.dataframe(df.rename(columns={"segment":"Segment","value":lab}),hide_index=True)
                st.caption("Since launch unless you say otherwise. Check the query to see how your question was read."); st.code(sql,language="sql")
