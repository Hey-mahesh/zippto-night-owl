"""Builds report/report.html from outputs/, then prints it to PDF with Chrome. Run from the repo root.
Optional: REPO_URL and DASHBOARD_URL environment variables add the links to the first page."""
import json, os, html, io, base64, shutil, subprocess, pandas as pd, duckdb
import matplotlib; matplotlib.use("svg"); import matplotlib.pyplot as plt
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False,"axes.edgecolor":"#bbb","axes.labelcolor":"#555","xtick.color":"#555","ytick.color":"#555","svg.fonttype":"path"})
B,O,G="#257de0","#f47230","#e8e8e8"
X=json.load(open("outputs/experiment.json")); A=json.load(open("outputs/answers.json")); FC=json.load(open("outputs/forecast.json"))
W=pd.read_csv("outputs/exp_weekly.csv"); S=pd.read_csv("outputs/scenarios.csv"); DQ=pd.read_csv("outputs/data_quality.csv").set_index("check").rows
CB=pd.read_csv("outputs/cm_band.csv"); CC=pd.read_csv("outputs/cm_city.csv"); DN=pd.read_csv("outputs/cm_day_night.csv"); CG=pd.read_csv("outputs/cm_group_night.csv").set_index("experiment_group")
DQ.index=[i.strip() for i in DQ.index]
F="'data/processed/fact_orders.parquet'"
ref=dict(duckdb.sql(f"select city, avg(refund_amt) from {F} where is_night and experiment_group='control' group by 1").fetchall())
cb=duckdb.sql(f"select city,hour_band,avg(cm) cm from {F} where since_launch group by all").df().pivot(index="city",columns="hour_band",values="cm")
def m(x,d=2): return ("-" if x<0 else "")+f"₹{abs(x):,.{d}f}"
def lk(x): return ("-" if x<0 else "")+f"₹{abs(x)/1e5:.2f} lakh"
def sc(c,s): return S[(S.city==c)&(S.scenario==s)].iloc[0]
def svg(fig):
    b=io.StringIO(); fig.savefig(b,format="svg",bbox_inches="tight"); plt.close(fig); s=b.getvalue(); return "<div class=fig>"+s[s.index("<svg"):]+"</div>"
def table(h,rows,cls=""): return f"<table class='{cls}'><tr>"+"".join(f"<th>{c}</th>" for c in h)+"</tr>"+"".join("<tr>"+"".join(f"<td>{c}</td>" for c in r)+"</tr>" for r in rows)+"</table>"
now,fee=sc("All","Current 50/50"),sc("All","Rs 25 for everyone"); bl,mu,gu,hy=[sc(c,"Rs 25 for everyone") for c in("Bengaluru","Mumbai","Gurugram","Hyderabad")]
plan=bl.cm_total+mu.cm_total; E=X["effects"]; nv=X["novelty"]; w1,w8=W.iloc[0],W.iloc[-1]

# charts
fig,ax=plt.subplots(figsize=(6.6,2.5)); ax.axhline(0,color="#888",lw=.8); ax.errorbar(W.week,W.lift,yerr=[W.lift-W.lift_lo,W.lift_hi-W.lift],color=B,lw=2,marker="o",ms=5,elinewidth=1,capsize=3)
for i in (0,7): ax.annotate(f"{W.lift[i]:+.0f}%".replace("-0","0"),(W.week[i],W.lift[i]),xytext=(9,3),textcoords="offset points",color="#222",weight="bold")
ax.set_ylabel("Lift in night orders, %"); ax.set_xlabel("Week since launch"); ax.grid(axis="y",color=G); ax.set_xlim(.7,8.6); c_nov=svg(fig)
fig,ax=plt.subplots(figsize=(6.6,2.6)); cs=["Bengaluru","Mumbai","Gurugram","Hyderabad"]
for i,(s,c,l) in enumerate((("Current 50/50",O,"Today (half free)"),("Rs 25 for everyone",B,"₹25 fee for everyone"))):
    v=[sc(x,s).cm_total/1e5 for x in cs]; bars=ax.bar([j+(i-.5)*.36 for j in range(4)],v,.33,color=c,label=l)
    for b_,y in zip(bars,v): ax.annotate(f"{y:.2f}",(b_.get_x()+b_.get_width()/2,y),xytext=(0,3 if y>0 else -11),textcoords="offset points",ha="center",color="#222",fontsize=8)
ax.axhline(0,color="#888",lw=.8); ax.set_xticks(range(4),cs); ax.set_ylabel("₹ lakh, 8 weeks"); ax.grid(axis="y",color=G); ax.set_axisbelow(True); ax.legend(frameon=False,loc="lower left"); ax.set_ylim(-3.4,1.3); c_city=svg(fig)
fig,ax=plt.subplots(figsize=(6.6,1.9)); n=DN[DN.is_night].iloc[0]; good=n.net_revenue-n.fee; steps=[("22% of net\ngoods value",good),("Delivery\nfee",n.fee),("Rider",-n.rider),("Packaging",-n.packaging),("Night\nstore",-n.store_cost)]; y=0
for i,(l,v) in enumerate(steps):
    ax.bar(i,v,.55,bottom=y,color=B if v>0 else O); ax.text(i,max(y,y+v)+3,f"{v:+.1f}",ha="center",color="#222"); y+=v
ax.bar(5,y,.55,color="#555"); ax.text(5,3,f"{y:.1f}",ha="center",color="#222",weight="bold"); ax.axhline(0,color="#888",lw=.8); ax.set_xticks(range(6),[s[0] for s in steps]+["Margin"]); ax.set_ylabel("₹ per night order"); ax.set_ylim(-28,138); c_wf=svg(fig)
nd=pd.read_csv("outputs/night_daily.csv",parse_dates=["d"]); f=pd.read_csv("outputs/forecast.csv",parse_dates=["date"])
fig,ax=plt.subplots(figsize=(6.6,2.1)); ax.plot(nd.d,nd.orders,color=B,lw=1.6,label="Actual"); ax.plot(f.date,f.forecast,color=O,lw=2,label="Forecast"); ax.fill_between(f.date,f.lo,f.hi,color=O,alpha=.15,lw=0); ax.set_ylim(0); ax.grid(axis="y",color=G); ax.set_ylabel("Night orders per day"); ax.legend(frameon=False,loc="lower left",ncol=2); c_fc=svg(fig)

links="".join(f"<b>{l}:</b> <a href='{os.environ[k]}'>{os.environ[k]}</a><br>" for l,k in (("Repo","REPO_URL"),("Dashboard","DASHBOARD_URL")) if os.environ.get(k))
memo=f"""<section class=memo><h1>Night delivery: keep two cities, end the free fee</h1>
<p class=meta>To: CFO, Zippto &nbsp;|&nbsp; From: Aditya Bhopale &nbsp;|&nbsp; Data: 28 September to 22 November 2026<br>{links}</p>
<p><b>Decision.</b> Charge every night customer the ₹25 fee. Keep nights in Bengaluru, keep Mumbai on an 8-week trial, and stop nights in Gurugram and Hyderabad. On the last 8 weeks' numbers, this turns a loss of {lk(-now.cm_total)} into a contribution of about {lk(plan)}.</p>
<p><b>You are right that nights burn cash.</b> Each night order lost {m(21.52)} after all costs, while each day order made {m(97.17)}. Growth is right that customers come back, but free delivery did not create that habit.</p>
<h3>Evidence</h3>
<ol><li><b>The loss is empty stores, not bad orders.</b> A night order earns {m(n.cm_before_store)} before the store cost. With the ₹25 fee, a store needs about {fee.breakeven_orders:.0f} orders a night to cover its ₹2,300. At control-group ordering rates, Bengaluru gets {bl.orders_per_store_night:.0f} and Mumbai {mu.orders_per_store_night:.0f}; Gurugram and Hyderabad get only about {gu.orders_per_store_night:.0f} each.</li>
<li><b>The free-delivery effect wore off.</b> It raised night orders by {E['night_orders_per_user']['lift']:.0f}% on average, but from {w1.lift:.0f}% in week 1 to about 0% in week 8. It did not measurably bring in more night customers ({100*E['conversion']['free']:.1f}% of users against {100*E['conversion']['control']:.1f}%).</li>
<li><b>Free delivery costs more than it earns.</b> It cut night margin by {m(-E['night_cm_per_user']['diff'])} per assigned user, or {-E['night_cm_per_user']['lift']:.0f}%. We found no significant rise in daytime orders to pay for it.</li></ol>
{c_city}<p class=cap>Night contribution by city over 8 weeks, ₹ lakh. The fee scenario applies control-group behaviour to all customers.</p>
<h3>Risks</h3>
<ul><li><b>Bengaluru's profit is thin.</b> It is {m(bl.cm_per_order)} per order, and the cost sheet leaves out refunds. If refunded goods are a total loss, refunds cost about {m(ref['Bengaluru'])} per night order and Bengaluru falls below zero.</li>
<li><b>Mumbai is a coin toss.</b> Its result with the fee is {lk(mu.cm_total)}, with a likely range of {lk(mu.lo)} to {lk(mu.hi)}. Close it if it averages under {mu.breakeven_orders:.0f} orders per store-night after 8 weeks.</li>
<li><b>Current free users may react to a new fee.</b> The control group never lost a free offer, so orders could dip more than we expect.</li></ul></section>"""

dqrows=[("Duplicate order rows",f"{DQ['Duplicate rows removed']:,}",f"Kept one row per <code>order_id</code>. {DQ['of which exact copies']:,} were exact copies, {DQ['of which same order in UTC and IST']:,} were the same order logged once in UTC and once in IST, and the rest differed only in city spelling. No pair disagreed on time, value or status."),
 ("UTC and IST mixed",f"{DQ['UTC timestamps converted to IST']:,}",f"Rows ending in <code>Z</code> (all from <code>legacy_pos</code>) got +5h30m. The {DQ['of which same order in UTC and IST']:,} cross-logged pairs match to the second after conversion, which proves the rule."),
 ("City spellings",f"{DQ['Non-standard city spellings fixed']:,}","Mapped Bangalore, BLR, Bombay, Gurgaon, Hyd and case or space variants to 4 names. The result agrees with the store's city on every row."),
 ("Test orders",f"{DQ['Test orders removed (raw rows)']:,}",f"Removed rows with <code>is_test</code>: ₹1 orders from customer C_TEST_QA. {DQ['Test orders removed (after de-dup)']:,} were left after de-duplication."),
 ("Refunds as negative rows",f"{DQ['Refund rows split out']:,}",f"Linked to the original order by ID and kept out of order counts. See the trap below."),
 ("Cancelled orders",f"{DQ['Cancelled rows excluded']:,}","Excluded, because the questions cover delivered orders only.")]
eff=[]
def row(l,k,fm,pct=True):
    e=E[k]; eff.append((l,fm(e['free']),fm(e['control']),(f"{fm(e['diff'])}" ),f"{fm(e['lo'])} to {fm(e['hi'])}","&lt;0.001" if e['p']<.001 else f"{e['p']:.3f}"))
pc=lambda x:f"{100*x:.2f}%"; n3=lambda x:f"{x:.3f}"
row("Conversion: ordered at night","conversion",pc); row("Night orders per user","night_orders_per_user",n3); row("Night orders per night buyer*","orders_per_night_buyer",n3); row("Repeat rate of night buyers*","repeat_rate_buyers",pc); row("Night AOV*","aov",m)
row("Margin per night order, before store*","cm_before_store_per_order",m); row("Night margin per user, before store","night_cm_per_user",m); row("Day orders per user","day_orders_per_user",n3); row("Day + night margin per user","total_cm_per_user",m)
bands=["00-01","01-02","02-03","03-04","06-11","11-16","16-20","20-24"]
p10=dict(duckdb.sql(f"select is_night, 100*avg((delivered_minutes<=10)::int) from {F} where since_launch group by 1").fetchall())
titles={"Q1":"Delivered orders after cleaning","Q2":"Net GMV by city since launch","Q3":"Night share of orders","Q4":"Average order value","Q5":"On-time %","Q6":"Contribution margin per order","Q7":"Most negative city per night order","Q8":"Night repeat rate","Q9":"Refund rate","Q10":"Duplicate rows removed","Q11":"Raw rows in UTC","Q12":"Night orders per assigned user"}
r=lambda q:A[q]["rows"]
nd2=lambda q,k,f_:" · ".join(f"{x['period'].title()} <b>{f_(x[k])}</b>" for x in r(q))
val={"Q1":f"<b>{r('Q1')[0]['delivered_orders']:,}</b>","Q2":"<br>".join(f"{x['rnk']}. {x['city']} <b>₹{x['net_gmv']:,.0f}</b>" for x in r("Q2")),"Q3":f"<b>{r('Q3')[0]['night_share_pct']}%</b> ({r('Q3')[0]['night_orders']:,} of {r('Q3')[0]['all_orders']:,})",
 "Q4":nd2("Q4","aov",m),"Q5":nd2("Q5","on_time_pct",lambda x:f"{x}%"),"Q6":nd2("Q6","cm_per_order",m),"Q7":f"<b>{r('Q7')[0]['city']}</b>, {m(r('Q7')[0]['cm_per_night_order'])} (Gurugram is close at {m(r('Q7')[1]['cm_per_night_order'])})",
 "Q8":f"<b>{r('Q8')[0]['repeat_rate_pct']}%</b> ({r('Q8')[0]['repeat_customers']:,} of {r('Q8')[0]['night_customers']:,})","Q9":nd2("Q9","refund_rate_pct",lambda x:f"{x}%"),"Q10":f"<b>{r('Q10')[0]['duplicate_rows_removed']:,}</b>","Q11":f"<b>{r('Q11')[0]['utc_rows']:,}</b>",
 "Q12":f"Free <b>{r('Q12')[0]['free_per_user']}</b> · Control <b>{r('Q12')[0]['control_per_user']}</b> · Lift <b>+{r('Q12')[0]['lift_pct']}%</b>"}
ten=next(b for b in X["balance"] if b["metric"]=="tenure"); pre=X["balance"][0]; ds=X["day_spill"]; sd=X["store_did"]; rs_=X["refund_sensitivity"][1]; bt=FC["backtest_mape"]
nb=X["new_night_buyers_by_week"]
body=memo+f"""
<section><h1>Report</h1>
<h2>1. Data quality</h2>
<p>The raw file has {DQ['Raw rows']:,} rows. After cleaning, {DQ['Clean event rows']:,} remain, of which <b>{DQ['Delivered orders']:,} are delivered orders</b>.</p>
{table(["Issue","Raw rows affected","Fix and check"],dqrows)}
<p class=cap>Counts for tests and duplicates overlap, so they do not add up one by one. The exact path is {DQ['Raw rows']:,} − {DQ['Duplicate rows removed']:,} duplicates = {DQ['Rows after de-duplication']:,}; − {DQ['Test orders removed (after de-dup)']:,} tests = {DQ['Clean event rows']:,}; − {DQ['Refund rows split out']:,} refunds − {DQ['Cancelled rows excluded']:,} cancelled = {DQ['Delivered orders']:,}. Refund and cancelled counts are after de-duplication and removal of tests.</p>
<p><b>Why time zones matter here.</b> Without the conversion we would count {DQ['Night orders if UTC were NOT converted']:,} night orders instead of {DQ['Night orders (correct)']:,}, and many of them would be the wrong orders: a UTC stamp of 01:30 is really 7 AM.</p>
<p><b>The refund trap.</b> Every refund row is stamped exactly 6 hours after its order. Using the refund's own time, {DQ['Refund rows that look like night by own timestamp']:,} refunds look like night refunds. Only {DQ['Refunds of night orders']:,} belong to night orders. We take day or night from the original order.</p>
<h2>2. Unit economics</h2>
<p><b>Night orders are not margin-positive after store costs.</b> Each one earns {m(n.cm_before_store)} before the store cost, but that cost is {m(n.store_cost)} per order, leaving {m(n.cm)}. Total night contribution over 8 weeks is {lk(now.cm_total)}.</p>
{c_wf}
<p class=cap>Night order build-up. Net revenue = 22% × (GMV − discount) + delivery fee. Average night GMV is {m(n.gmv)} and discount {m(n.discount)}.</p>
{table(["Since launch","Orders","GMV","Net revenue","Rider","Packaging","Night store","Margin"],[(("Night " if x.is_night else "Day ")+x.city,f"{x.orders:,}",m(x.gmv),m(x.net_revenue),m(x.rider),m(x.packaging),m(x.store_cost),f"<b>{m(x.cm)}</b>") for x in CC.sort_values(["is_night","cm"],ascending=False).itertuples()],"num")}
<h3>Margin per order by hour band and city (₹)</h3>
{table(["City"]+bands,[[c]+[f"{cb.loc[c,b_]:.1f}" for b_ in bands] for c in cs],"num")}
<p>City drives the loss, not the hour. All four night hours lose about the same per order, so closing at 3 AM would not help: the store cost is fixed per night, and each extra order still adds about ₹49. There are no orders between 4 and 6 AM.</p>
<p>All 896 store-nights (16 stores × 56 nights) had orders, so no store cost is left unallocated. The cost sheet has no refund cost. If refunds also lose their goods margin, a night order makes {m(rs_['margin_lost'])}; if the refunded goods are a total loss, {m(rs_['full_loss'])}.</p>
<h2>3. The 12 questions</h2>
{table(["#","Question","Answer"],[(q[1:],titles[q],val[q]) for q in titles],"keep")}
<p><b>Read question 5 with care.</b> Night orders are promised in 15 minutes and day orders in 10. Held to 10 minutes, only {p10[True]:.1f}% of night orders would be on time, against {p10[False]:.1f}% by day.</p>
<p>The queries are in the appendix and in <code>sql/03_questions.sql</code>. A separate pandas script recalculates all 12 from the raw file and matches every one.</p>
<h2>4. Experiment: free delivery against control</h2>
<p><b>Free delivery made night customers order more for a few weeks. It did not bring in more of them, and it lost money.</b></p>
<h3>Was the split fair?</h3>
<p>Yes. The groups have {X['n_free']:,} and {X['n_control']:,} users (p = {X['srm_p']:.2f} against a 50/50 split). Orders before launch match at {pre['free']:.2f} and {pre['control']:.2f} per user (p = {pre['p']:.2f}), and so does the city mix (p = {X['city_balance_p']:.2f}). One check stands out: control customers signed up about {ten['control']-ten['free']:.0f} days earlier (p = {ten['p']:.3f}). The gap is tiny ({abs(ten['smd']):.3f} standard deviations), and adjusting for it, city and past orders leaves the effect the same: +{X['adjusted_diff'][0]:.3f} orders per user, against +{E['night_orders_per_user']['diff']:.3f} unadjusted.</p>
<h3>What changed</h3>
{table(["Since launch","Free","Control","Difference","95% CI","p"],eff,"num")}
<p class=cap>Users are the unit of analysis. Rows marked * include only people who ordered at night, so they are descriptive and not a clean random comparison. AOV and margin per order use a bootstrap by customer. Store cost is left out because it is the same for both groups.</p>
<h3>Did it last?</h3>
{c_nov}
<p class=cap>Weekly lift in night orders per assigned user, with 95% confidence intervals.</p>
<p>No. Free-group orders fell by about {100*(1-nv['weekly_ratio']):.1f}% a week relative to control (95% CI {100*(1-nv['ratio_ci'][1]):.1f}% to {100*(1-nv['ratio_ci'][0]):.1f}%, p &lt; 0.001). Over the last two weeks it was {X['last_two_weeks']['lift']:.1f}%, with a range of {X['last_two_weeks']['lift_lo']:.1f}% to {X['last_two_weeks']['lift_hi']:.1f}%, so it could be zero. The control group stayed flat, so this is the offer wearing off and not nights losing appeal.</p>
<h3>Is there a night habit?</h3>
<p>There is a loyal group, but no sign that it is growing. {r('Q8')[0]['repeat_rate_pct']}% of night customers ordered again. However, new night customers fell from {nb['1']:,} in week 1 to {nb['8']:,} in week 8, and control orders per user did not rise significantly (p = {nv['control_p']:.2f}). Repeat rate also needs context: the same measure for day orders is 80.2%.</p>
<h3>Could this result be wrong?</h3>
<ul><li><b>The end point is uncertain.</b> Week 8 alone allows for a lift of {w8.lift_lo:.0f}% to +{w8.lift_hi:.0f}%. The trend is much firmer than any one week.</li>
<li><b>It tests the free fee, not night delivery itself.</b> Every user could order at night, so the experiment cannot say what nights as a whole add.</li>
<li><b>Groups may have affected each other.</b> They share stores and riders, so extra free orders could have slowed control deliveries.</li>
<li><b>To pay for itself</b>, free delivery would need about {100*(CG.cm_before_store['control']/CG.cm_before_store['free_delivery']-1):.0f}% more night orders. Its best week reached {W.lift.max():.0f}%. Even a large error in our estimate would not change the decision.</li></ul>
<h2>5. Dashboard</h2>
<p>The Streamlit app (<code>app.py</code>) shows orders, GMV, AOV, margin per order, repeat rate and on-time %, with filters for day or night, city, hour band, week and experiment group. It drills down from city to store to single orders. An automated test checks its headline figures against the answer table.</p>
<h2>6. Bonus</h2>
<h3>Do night users order more in the day?</h3>
<p><b>No.</b> Free-delivery users placed {E['day_orders_per_user']['free']:.2f} day orders against {E['day_orders_per_user']['control']:.2f} for control (p = {E['day_orders_per_user']['p']:.2f}). Night customers went from {ds['buyer_pre']:.2f} day orders each before launch to {ds['buyer_post']:.2f} after; everyone else went from {ds['other_pre']:.2f} to {ds['other_post']:.2f}. That gap is not significant (p = {ds['did'][3]:.2f}). Nights did not eat into day sales either: day orders at night-enabled stores grew {sd['enabled']:.1f}%, against {sd['not_enabled']:.1f}% elsewhere (p = {sd['p']:.2f}).</p>
<h3>Four-week night demand forecast</h3>
{c_fc}
<p>We expect about <b>{FC['weekly'][0]:,.0f} night orders a week</b>, or {FC['total']:,.0f} from 23 November to 20 December, if nothing changes. We compared five methods on four 14-day holdouts. A simple average of the last two weeks won, with an average error of {bt['last-2-weeks average']:.1f}%. The shaded band shows the usual day-to-day miss. It does not cover holidays, or the changes we recommend: ending night service in two cities would remove about {FC['city_total']['Gurugram']+FC['city_total']['Hyderabad']:,.0f} of these orders.</p>
<h3>Ask the data</h3><p>The dashboard has a question box that turns plain English into a query and shows that query. It uses fixed rules, not a language model, so it cannot make up a number.</p>
<h2>7. AI judgment</h2>
<p><b>Where AI helped.</b> Claude (Anthropic) wrote the SQL, the statistics code, the dashboard and the first draft of this report, and suggested the checks for hidden data problems.</p>
<p><b>How it was checked.</b></p>
<ul><li>All 12 answers were recalculated in pandas straight from the raw file, using separate code (<code>analysis/verify.py</code>).</li><li>The time zone rule was tested on {DQ['of which same order in UTC and IST']:,} orders logged in both formats.</li><li>The experiment result was tested three ways: a standard test, a version adjusted for customer differences, and 2,000 random reshuffles, none of which gave a gap this large.</li></ul>
<p><b>Where it was wrong.</b> The first forecast fitted a straight-line trend and predicted falling night demand: {FC['trend_total']:,.0f} orders over four weeks. The fall was only the free-delivery effect fading, which was close to finished, while control demand was flat. "Same day last week" beat the AI's model on the holdout, which exposed the mistake. The final version tests five methods on four holdouts and predicts {FC['total']:,.0f}.</p>
</section>
<section><h1>Appendix: queries</h1><p>These run on tables built by <code>sql/01_clean.sql</code> and <code>sql/02_unit_economics.sql</code>.</p>
{"".join(f"<div class=qq><h3>{q}. {titles[q]}</h3><p>{val[q]}</p><pre>{html.escape(A[q]['sql'])}</pre></div>" for q in titles)}</section>"""
css="""@page{size:A4;margin:17mm 18mm}*{box-sizing:border-box}body{font:11pt/1.42 'Liberation Sans',Arial,sans-serif;color:#191919;margin:0}h1{font-size:19pt;line-height:1.2;margin:0 0 6pt}h2{font-size:14.5pt;margin:18pt 0 5pt;break-after:avoid}h3{font-size:11.5pt;margin:10pt 0 3pt;break-after:avoid}p{margin:0 0 7pt}ul,ol{margin:0 0 7pt;padding-left:17pt}li{margin-bottom:3pt}section{break-after:page}section:last-child{break-after:auto}
.meta,.cap{color:#555;font-size:9.5pt}table{border-collapse:collapse;width:100%;margin:4pt 0 8pt;font-size:9.5pt}th{text-align:left;border-bottom:1.2pt solid #555;padding:3pt 5pt;vertical-align:bottom}td{border-bottom:.5pt solid #ddd;padding:3pt 5pt;vertical-align:top}tr{break-inside:avoid}.num td:not(:first-child),.num th:not(:first-child){text-align:right;white-space:nowrap}.num th:not(:first-child){white-space:normal}
.keep{break-inside:avoid}.fig{text-align:center;break-inside:avoid;break-after:avoid}.fig svg{max-width:100%;height:auto}pre{font:8.3pt/1.35 'Liberation Mono',monospace;background:#f5f5f5;padding:6pt;white-space:pre-wrap;margin:0}.qq{break-inside:avoid;margin-bottom:9pt}code{font-family:'Liberation Mono',monospace;font-size:.9em}
.memo{font-size:11pt;line-height:1.33}.memo p{margin-bottom:5pt}.memo .fig svg{height:155pt;width:auto}.memo h3{margin-top:6pt}.memo .cap{margin:0}a{color:#1b62b5}"""
def pdf(b,name):
    open(f"report/{name}.html","w").write(f"<!doctype html><html lang=en><meta charset=utf-8><title>Zippto Night Owl</title><style>{css}</style><body>{b}</body></html>")
    ch=shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chrome")
    subprocess.run([ch,"--headless","--no-sandbox","--disable-gpu","--no-pdf-header-footer",f"--print-to-pdf=report/{name}.pdf",f"file://{os.getcwd()}/report/{name}.html"],check=True,capture_output=True); os.remove(f"report/{name}.html")
pdf(body,"Zippto_Night_Owl_Report"); pdf(memo,"CFO_Memo")
