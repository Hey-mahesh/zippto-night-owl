"""Bonus: 4-week night demand forecast. Candidates are compared on rolling 14-day holdouts; the lowest error wins."""
import json, numpy as np, pandas as pd, duckdb, statsmodels.api as sm
d=duckdb.sql("""SELECT order_date::DATE d, city, count(*) n FROM 'data/processed/fact_orders.parquet' WHERE is_night AND since_launch GROUP BY ALL""").df()
d["d"]=pd.to_datetime(d.d); tot=d.groupby("d").n.sum().astype(float)
def X(idx,trend):
    x=pd.get_dummies(pd.Categorical(idx.dayofweek,categories=range(7)),drop_first=True).astype(float); x.index=idx; x.insert(0,"const",1.0)
    if trend: x["t"]=(idx-tot.index[0]).days/7
    return x
def glm(trend): return lambda y,idx: sm.GLM(y,X(y.index,trend),family=sm.families.Poisson()).fit().predict(X(idx,trend)).values
def recent(y,idx):   # level = last 14 days, weekday shape = all history so far
    shape=y.groupby(y.index.dayofweek).mean()/y.mean(); return y[-14:].mean()*shape.loc[idx.dayofweek].values
M={"weekday + linear trend":glm(True),"weekday, no trend":glm(False),"same day last week":lambda y,idx:np.resize(y[-7:].values,len(idx)),
   "last-2-weeks level x weekday":recent,"last-2-weeks average":lambda y,idx:np.full(len(idx),y[-14:].mean())}
err={k:[] for k in M}; rat=[]
for cut in (21,28,35,42):
    y,te=tot[:cut],tot[cut:cut+14]
    for k,f in M.items(): err[k].append(100*np.mean(np.abs(te-f(y,te.index))/te))
bt={k:float(np.mean(v)) for k,v in err.items()}; best=min(bt,key=bt.get)
for cut in (21,28,35,42): te=tot[cut:cut+14]; rat+=list(te/M[best](tot[:cut],te.index)-1)
sd=np.sqrt(np.mean(np.square(rat)))
fut=pd.date_range("2026-11-23",periods=28); p=M[best](tot,fut)
f=pd.DataFrame({"date":fut,"forecast":p,"lo":p*(1-1.96*sd),"hi":p*(1+1.96*sd)}); f.to_csv("outputs/forecast.csv",index=False)
tot.rename("orders").to_csv("outputs/night_daily.csv")
sh=d[d.d>="2026-11-09"].groupby("city").n.sum(); sh=sh/sh.sum()
tr=M["weekday + linear trend"](tot,fut).sum()
json.dump(dict(backtest_mape=bt,by_cut=err,chosen=best,weekly=[float(x) for x in f.groupby(np.arange(28)//7).forecast.sum()],total=float(p.sum()),trend_total=float(tr),err_sd=float(sd),
  city_total={c:float(v*p.sum()) for c,v in sh.items()}),open("outputs/forecast.json","w"),indent=1)
if __name__=="__main__": print(open("outputs/forecast.json").read())
