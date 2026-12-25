"""M4 experiment readout + habit tests. Unit of analysis = assigned customer (intention to treat).
Run after run_pipeline.py. Writes outputs/experiment.json and outputs/exp_weekly.csv"""
import json, numpy as np, pandas as pd, duckdb
from scipy import stats
import statsmodels.api as sm
rng = np.random.default_rng(42)
con = duckdb.connect()
F, A = "'data/processed/fact_orders.parquet'", "'data/processed/assignment.parquet'"
u = con.sql(f"""
 SELECT a.customer_id, a.experiment_group='free_delivery' AS t, c.city, date_diff('day', c.signup_date, DATE '2026-09-28') AS tenure,
  coalesce(f.pre_n,0) pre_n, coalesce(f.pre_gmv,0) pre_gmv, coalesce(f.night_n,0) night_n, coalesce(f.night_gmv,0) night_gmv,
  coalesce(f.night_cm,0) night_cm, coalesce(f.day_n,0) day_n, coalesce(f.day_cm,0) day_cm,
  coalesce(f.n_early,0) n_early, coalesce(f.n_late,0) n_late
 FROM {A} a JOIN 'data/raw/customers.csv' c USING (customer_id)
 LEFT JOIN (SELECT customer_id, count(*) FILTER (NOT since_launch) pre_n, sum(gmv) FILTER (NOT since_launch) pre_gmv,
   count(*) FILTER (since_launch AND is_night) night_n, sum(gmv) FILTER (since_launch AND is_night) night_gmv,
   sum(cm_before_store) FILTER (since_launch AND is_night) night_cm,
   count(*) FILTER (since_launch AND NOT is_night) day_n, sum(cm_before_store) FILTER (since_launch AND NOT is_night) day_cm,
   count(*) FILTER (since_launch AND is_night AND week_no<=12) n_early, count(*) FILTER (since_launch AND is_night AND week_no>12) n_late
   FROM {F} GROUP BY 1) f USING (customer_id) ORDER BY customer_id""").df()
T, C = u[u.t], u[~u.t]
out = {"n_free": len(T), "n_control": len(C)}

# ---- randomisation
out["srm_p"] = stats.chisquare([len(T), len(C)]).pvalue
bal = []
for v in ("pre_n","pre_gmv","tenure"):
    bal.append(dict(metric=v, free=T[v].mean(), control=C[v].mean(),
      smd=(T[v].mean()-C[v].mean())/np.sqrt((T[v].var()+C[v].var())/2), p=stats.ttest_ind(T[v],C[v],equal_var=False).pvalue))
out["balance"] = bal
out["city_balance_p"] = stats.chi2_contingency(pd.crosstab(u.city,u.t))[1]

# ---- effects
def mean_diff(a, b):
    d = a.mean()-b.mean(); se = np.sqrt(a.var()/len(a)+b.var()/len(b))
    # delta-method CI for the ratio of means (log scale)
    r = a.mean()/b.mean() if b.mean() else np.nan
    sl = np.sqrt(a.var()/len(a)/a.mean()**2 + b.var()/len(b)/b.mean()**2)
    z = abs(d/se)
    return dict(free=a.mean(), control=b.mean(), diff=d, lo=d-1.96*se, hi=d+1.96*se, p=2*stats.norm.sf(z),
                lift=100*(r-1), lift_lo=100*(r*np.exp(-1.96*sl)-1), lift_hi=100*(r*np.exp(1.96*sl)-1))
E = {}
E["conversion"] = mean_diff((T.night_n>0).astype(float),(C.night_n>0).astype(float))
E["night_orders_per_user"] = mean_diff(T.night_n, C.night_n)
E["orders_per_night_buyer"] = mean_diff(T.night_n[T.night_n>0], C.night_n[C.night_n>0])
E["repeat_rate_buyers"] = mean_diff((T.night_n[T.night_n>0]>=2).astype(float),(C.night_n[C.night_n>0]>=2).astype(float))
E["night_cm_per_user"] = mean_diff(T.night_cm, C.night_cm)
E["day_orders_per_user"] = mean_diff(T.day_n, C.day_n)
E["day_cm_per_user"] = mean_diff(T.day_cm, C.day_cm)
E["total_cm_per_user"] = mean_diff(T.day_cm+T.night_cm, C.day_cm+C.night_cm)
# AOV and margin per order are ratios: bootstrap customers, not orders
def ratio_boot(num, den, B=2000):
    r = {}
    for k,g in (("free",T),("control",C)):
        g = g[g[den]>0]; n=len(g); x=g[num].to_numpy(); y=g[den].to_numpy()
        ix = rng.integers(0,n,(B,n)); r[k]=(x.sum()/y.sum(), x[ix].sum(1)/y[ix].sum(1))
    d = r["free"][1]-r["control"][1]; pt = r["free"][0]-r["control"][0]
    return dict(free=r["free"][0], control=r["control"][0], diff=pt, lo=np.quantile(d,.025), hi=np.quantile(d,.975), p=2*stats.norm.sf(abs(pt/d.std())))
E["aov"] = ratio_boot("night_gmv","night_n"); E["cm_before_store_per_order"] = ratio_boot("night_cm","night_n")
out["effects"] = E
# robustness: regression adjusted for pre-period orders, tenure and city; permutation test
X = pd.concat([u.t.astype(float), u.pre_n, u.tenure, pd.get_dummies(u.city,drop_first=True).astype(float)],axis=1)
m = sm.OLS(u.night_n, sm.add_constant(X)).fit(cov_type="HC1")
out["adjusted_diff"] = [m.params["t"], *m.conf_int().loc["t"]]
y=u.night_n.to_numpy(); obs=y[u.t].mean()-y[~u.t].mean(); k=len(T); tot=y.sum(); perm=[]
for _ in range(2000):
    s=y[rng.permutation(len(y))[:k]].sum(); perm.append(s/k-(tot-s)/(len(y)-k))
out["perm_extreme_of_2000"] = int((np.abs(perm)>=abs(obs)).sum())
# minimum detectable lift, 80% power
se=np.sqrt(T.night_n.var()/len(T)+C.night_n.var()/len(C)); out["mde_lift_pct"]=100*2.8*se/C.night_n.mean()

# ---- novelty: weekly lift
w = con.sql(f"""SELECT customer_id, week_no, count(*) n FROM {F} WHERE since_launch AND is_night GROUP BY ALL""").df()
rows=[]
for wk in range(9,17):
    n=u.customer_id.map(w[w.week_no==wk].set_index("customer_id").n).fillna(0)
    e=mean_diff(n[u.t],n[~u.t]); cv=mean_diff((n[u.t]>0).astype(float),(n[~u.t]>0).astype(float))
    rows.append(dict(week=wk-8, **{k:e[k] for k in("free","control","lift","lift_lo","lift_hi","p")}, conv_free=cv["free"], conv_control=cv["control"]))
W=pd.DataFrame(rows); W.to_csv("outputs/exp_weekly.csv",index=False)
# trend: customer-week Poisson with customer-clustered errors, group x week
p=u[["customer_id","t"]].merge(pd.DataFrame({"week_no":range(9,17)}),how="cross").merge(w,how="left").fillna({"n":0})
p["wk"]=p.week_no-9; p["t"]=p.t.astype(float); p["txw"]=p.t*p.wk
g=sm.GLM(p.n, sm.add_constant(p[["t","wk","txw"]]), family=sm.families.Poisson()).fit(cov_type="cluster",cov_kwds={"groups":p.customer_id.astype("category").cat.codes})
ci=g.conf_int(); out["novelty"]={"start_lift":100*(np.exp(g.params["t"])-1),"weekly_ratio":np.exp(g.params["txw"]),
  "ratio_ci":list(np.exp(ci.loc["txw"])),"p":g.pvalues["txw"],"fitted_week8_lift":100*(np.exp(g.params["t"]+7*g.params["txw"])-1),
  "control_weekly_ratio":np.exp(g.params["wk"]),"control_ci":list(np.exp(ci.loc["wk"])),"control_p":g.pvalues["wk"]}
out["first_half"]=mean_diff(T.n_early,C.n_early); out["second_half"]=mean_diff(T.n_late,C.n_late)
out["last_two_weeks"]=(lambda n: mean_diff(n[u.t],n[~u.t]))(u.customer_id.map(w[w.week_no>=15].groupby("customer_id").n.sum()).fillna(0))
# by city
out["city"]={c:mean_diff(T.night_n[T.city==c],C.night_n[C.city==c]) for c in sorted(u.city.unique())}

# ---- habit
# (a) does an acquired night customer order more as weeks pass? cohort = first night order in weeks 1-2
first=w.groupby("customer_id").week_no.min(); H=[]
for grp in (True,False):
    ids=set(first[first<=10].index)&set(u.customer_id[u.t==grp]); x=w[w.customer_id.isin(ids)]
    for wk in range(11,17): H.append(dict(group="free_delivery" if grp else "control",week=wk-8,active=x[x.week_no==wk].customer_id.nunique()/len(ids),orders=x[x.week_no==wk].n.sum()/len(ids),n=len(ids)))
pd.DataFrame(H).to_csv("outputs/cohort_retention.csv",index=False)
out["new_night_buyers_by_week"]={int(k-8):int(v) for k,v in first.value_counts().sort_index().items()}
# (b) day ordering, night users vs others, before and after launch
u["buyer"]=u.night_n>0
u["d"]=u.day_n-u.pre_n
b,nb=u[u.buyer],u[~u.buyer]
out["day_spill"]={"buyer_pre":b.pre_n.mean(),"buyer_post":b.day_n.mean(),"other_pre":nb.pre_n.mean(),"other_post":nb.day_n.mean(),
  "did":(lambda e:[e["diff"],e["lo"],e["hi"],e["p"]])(mean_diff(b.d,nb.d))}
# (c) store-level: did night-enabled stores gain or lose day orders?
s=con.sql(f"""SELECT store_id, s.night_enabled e, count(*) FILTER (NOT since_launch) pre, count(*) FILTER (since_launch AND NOT is_night) post FROM {F} JOIN 'data/raw/stores.csv' s USING(store_id) GROUP BY ALL""").df()
s["g"]=100*(s.post/s.pre-1); e=stats.ttest_ind(s.g[s.e],s.g[~s.e],equal_var=False); ci=e.confidence_interval()
out["store_did"]={"enabled":s.g[s.e].mean(),"not_enabled":s.g[~s.e].mean(),"diff":s.g[s.e].mean()-s.g[~s.e].mean(),"lo":ci.low,"hi":ci.high,"p":e.pvalue}

# ---- scenarios: what if everyone paid Rs 25 (control behaviour) or everyone got it free?
grid=con.sql("SELECT city,sum(store_cost) c, count(*) sn FROM 'data/processed/store_nights.parquet' GROUP BY 1 ORDER BY 1").df().set_index("city")
S=[]
Bn=2000
for city in list(grid.index)+["All"]:
    q=u if city=="All" else u[u.city==city]; N=len(q); cost=grid.c.sum() if city=="All" else grid.c[city]; sn=grid.sn.sum() if city=="All" else grid.sn[city]
    for name,gg in (("Rs 25 for everyone",q[~q.t]),("Free for everyone",q[q.t]),("Current 50/50",q)):
        cm=gg.night_cm.to_numpy(); n=gg.night_n.to_numpy(); ix=rng.integers(0,len(gg),(Bn,len(gg))) if len(gg)<30000 else None
        tot=cm.mean()*N-cost
        se=cm.std()/np.sqrt(len(cm))*N
        o=n.mean()*N
        S.append(dict(city=city,scenario=name,orders=o,orders_per_store_night=o/sn,cm_total=tot,lo=tot-1.96*se,hi=tot+1.96*se,cm_per_order=tot/o,
                      cm_before_store=cm.sum()/n.sum(),breakeven_orders=2300/(cm.sum()/n.sum())))
pd.DataFrame(S).to_csv("outputs/scenarios.csv",index=False)
# refund sensitivity
R=con.sql(f"""SELECT is_night, avg(cm) cm, avg(cm-0.22*refund_amt) margin_lost, avg(cm-refund_amt) full_loss FROM {F} WHERE since_launch GROUP BY 1 ORDER BY 1""").df()
out["refund_sensitivity"]=R.to_dict("records")
json.dump(out,open("outputs/experiment.json","w"),indent=1,default=float)
if __name__=="__main__":
    print(json.dumps(out,indent=1,default=float)); print(W.round(3).to_string()); print(pd.DataFrame(H).round(3).to_string()); print(pd.DataFrame(S).round(1).to_string()); print(s.to_string())
