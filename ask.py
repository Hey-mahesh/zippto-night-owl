"""Keyless "ask the data": turns a plain-English question into one safe SQL query using a fixed vocabulary.
It does not use an LLM, so it can never invent a number; if it does not understand, it says so."""
import re
METRICS = [  # first match wins; order matters
 (r"repeat", "Repeat rate %", None),
 (r"on[- ]?time|late|punctual", "On-time %", "100*avg(on_time::INT)"),
 (r"refund", "Refund rate %", "100*sum(refund_amt)/sum(gmv)"),
 (r"margin|profit|contribution|\bcm\b|burn|loss|los(e|ing)|money", "Margin per order (Rs)", "sum(cm)/count(*)"),
 (r"net gmv|net sales", "Net GMV (Rs)", "sum(gmv-refund_amt)"),
 (r"aov|average order|basket", "AOV (Rs)", "avg(gmv)"),
 (r"gmv|sales|revenue", "GMV (Rs)", "sum(gmv)"),
 (r"discount|promo", "Discount per order (Rs)", "avg(discount)"),
 (r"customers|users|buyers", "Customers", "count(DISTINCT customer_id)"),
 (r"orders?|how many|volume|demand", "Orders", "count(*)")]
DIMS = [(r"stores?\b","store_id"),(r"cit(y|ies)","city"),(r"hour|time band|band","hour_band"),(r"week","week_no"),
        (r"group|experiment|free.*(vs|versus|and|or).*control|control.*(vs|versus|and|or).*free","experiment_group"),
        (r"night.*(vs|versus|and|or|than).*day\b|day\b.*(vs|versus|and|or|than).*night","CASE WHEN is_night THEN 'night' ELSE 'day' END")]
CITIES = {"bengaluru":"Bengaluru","bangalore":"Bengaluru","blr":"Bengaluru","mumbai":"Mumbai","bombay":"Mumbai","gurugram":"Gurugram","gurgaon":"Gurugram","hyderabad":"Hyderabad","hyd":"Hyderabad"}

def to_sql(q):
    s = q.lower().strip()
    m = next(((l,e) for p,l,e in METRICS if re.search(p,s)), None)
    if not m: return None
    label, expr = m
    dim = None; best = re.search(r"\b(which|by|per|each|across)\s+(\w+(?: \w+)?)", s)
    if best: dim = next((d for p,d in DIMS[:5] if re.search(p,best.group(2))), None)
    if not dim: dim = next((d for p,d in reversed(DIMS) if re.search(p,s) and not (d=="week_no" and re.search(r"week \d",s))), None)
    where = ["true" if re.search(r"all (16|sixteen)|before launch|since august|overall period",s) else "since_launch"]
    if "before launch" in s: where = ["NOT since_launch"]
    found = sorted({v for k,v in CITIES.items() if re.search(rf"\b{k}\b",s)})
    if found:
        where.append("city IN (" + ",".join(f"'{c}'" for c in found) + ")")
        if len(found)>1 and not dim: dim="city"
    if not (dim or "").startswith("CASE"):
        if "night" in s: where.append("is_night")
        elif re.search(r"\bday(time)?\b",s) : where.append("NOT is_night")
    if dim!="experiment_group":
        if "control" in s: where.append("experiment_group='control'")
        elif "free" in s: where.append("experiment_group='free_delivery'")
    w = re.search(r"week (\d+)", s)
    if w: where.append(f"week_no={int(w.group(1))}")
    W = " AND ".join(where)
    if expr is None:   # repeat rate needs a per-customer step
        g = f"{dim} AS segment, " if dim else ""
        return label, dim, (f"SELECT {'segment, ' if dim else ''}round(100.0*count(*) FILTER (n>=2)/count(*),2) AS value\n"
            f"FROM (SELECT {g}customer_id, count(*) n FROM fact WHERE {W} GROUP BY ALL)" + ("\nGROUP BY segment ORDER BY segment" if dim else ""))
    if dim:
        order = "segment" if dim in ("week_no","hour_band") else ("value ASC" if re.search(r"worst|lowest|least|negative",s) else "value DESC")
        return label, dim, f"SELECT {dim} AS segment, round({expr},2) AS value\nFROM fact WHERE {W}\nGROUP BY 1 ORDER BY {order}"
    return label, None, f"SELECT round({expr},2) AS value\nFROM fact WHERE {W}"
