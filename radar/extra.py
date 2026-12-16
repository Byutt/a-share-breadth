"""Supplementary aggregates. Neither proxy multiples nor financing enter V1/V2."""
import math
from statistics import median
from radar.panel import constituents
from radar.source import query, positive, UNIVERSE, day

def daily_snapshot(db,d):
    rows=query("daily_basic",{"trade_date":d},"ts_code,trade_date,pe,pe_ttm,pb,turnover_rate,total_mv")
    if not 3000<len(rows)<6000 or any(str(r["trade_date"])!=d for r in rows):
        raise ValueError("daily_basic page")
    by_code={r["ts_code"]:r for r in rows}
    if len(by_code)!=len(rows):
        raise ValueError("daily_basic duplicate")
    summary={}
    for code in list(UNIVERSE)[1:]:
        t,w=constituents(db,code,d)
        result={}
        for key in ("pe","pe_ttm","pb","turnover_rate"):
            good=[(x,positive(by_code.get(s,{}).get(key))) for s,x in w.items()]
            good=[(x,v) for x,v in good if v]
            mass=sum(x for x,v in good)
            result[key+"Coverage"]=mass/100
            if mass>=80:
                result[key]=sum(x*v for x,v in good)/mass if key=="turnover_rate" else mass/sum(x/v for x,v in good)
        summary[code]=result
    db.setdefault("proxy",{})[d]=summary
    return by_code

def extended(db,budget):
    cal=db["cal"]
    last=cal[-1]
    proxy=db.setdefault("proxy",{})
    db.setdefault("credit",{})
    for d in (last,cal[-2],cal[-6],cal[-7]):
        if d in db["credit"]:
            continue
        try:
            rows=query("margin_detail",{"trade_date":d},"trade_date,ts_code,rzye")
            if 1500<len(rows)<6000 and all(str(r["trade_date"])==d for r in rows):
                db["credit"][d]={r["ts_code"]:float(r["rzye"]) for r in rows if r["rzye"] is not None}
        except Exception as e:
            print("credit unavailable",type(e).__name__)
            break
    db["credit"]={t:r for t,r in db["credit"].items() if t>=cal[-10]}
    todo=[t for t in reversed(cal[-1270:]) if t not in proxy]
    for d in todo[:budget]:
        try:
            by_code=daily_snapshot(db,d)
            if d==last:
                save_multiples(db,d,by_code)
        except Exception as e:
            print("proxy stopped",type(e).__name__)
            break
    print("proxy days",len(proxy),"financing dates",sorted(db["credit"]))

def extras(db,code,w,d):
    proxy=db.get("proxy",{})
    v=proxy.get(d,{}).get(code,{})
    result={"proxyDays":sum("pe_ttm" in s.get(code,{}) for s in proxy.values()),
            "turnover":v.get("turnover_rate",0)/100 or None}
    for k in ("pe","pe_ttm","pb"):
        result[k+"Proxy"]=v.get(k)
    credit=db.get("credit",{})
    days=db["cal"]
    a=max((t for t in days[-2:] if t in credit),default=None)
    if a:
        b=days[days.index(a)-5]
        result["creditDate"]=a
        common=w.keys() & credit[a].keys() & credit.get(b,{}).keys()
        if sum(w[s] for s in common)>=75 and sum(credit[b][s] for s in common)>0:
            result["credit5"]=sum(credit[a][s] for s in common)/sum(credit[b][s] for s in common)-1
    return result

def save_multiples(store,d,raw):
    store.setdefault("ttm",{})[d]={s:positive(v["pe_ttm"]) for s,v in raw.items()}
    store.setdefault("caps",{})[d]={s:positive(v["total_mv"]) for s,v in raw.items()}

def matched_multiples(db):
    # Upgrade older snapshots that contained only market caps, never price levels.
    archive=db.get("forecastArchive",{})
    latest=db["cal"][-1]
    todo=[(archive,t) for t in sorted(archive.get("caps",{})) if t not in archive.get("ttm",{})]
    if latest not in db.get("ttm",{}):
        todo.append((db,latest))
    for store,t in todo:
        try:
            save_multiples(store,t,daily_snapshot(db,t))
        except Exception as exc:
            print("Matched valuation unavailable",t,type(exc).__name__)
            break
    for key in ("ttm","caps"):
        db[key]={d:m for d,m in db.get(key,{}).items() if d==latest}
    print("Matched valuation dates",len(archive.get("ttm",{})),len(db.get("ttm",{})))
