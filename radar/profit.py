"""Counterfactual net open-to-open exit windows. Output intervals, never quotes."""
from statistics import mean,median
from radar.backtest import COST,HORIZONS

LIMIT=240
def analyze(d,o,entry,signal,scheduled=None):
    # A k-session holding period runs from entry open to open k sessions later.
    end=min(len(d)-1,entry+LIMIT)
    out=dict(signal=signal,entry=d[entry],observed=end-entry,complete=end-entry==LIMIT,
             first=None,last=None,best=None,worst=None,ranges=[],positive=0,fixed={},
             scheduled=scheduled)
    def point(i):
        return dict(day=i-entry,date=d[i],net=(o[i]/o[entry])*(1-COST)**2-1)
    active=None
    for i in range(entry+1,end+1):
        p=point(i)
        if p["day"] in HORIZONS:
            out["fixed"][str(p["day"])]=p["net"]
        if not out["best"] or p["net"]>out["best"]["net"]:
            out["best"]=p
        if not out["worst"] or p["net"]<out["worst"]["net"]:
            out["worst"]=p
        if p["net"]>0:
            if not active:
                active=[p["day"],p["day"],p["date"],p["date"]]
                out["ranges"].append(active)
            active[1]=p["day"]
            active[3]=p["date"]
            out["positive"]+=1
            out["first"]=out["first"] or p
            out["last"]=p
        else:
            active=None
    return out

def study(d,o,tests,events,anchors):
    ix={v:i for i,v in enumerate(d)}
    result={}
    for key in ("P0.1","PE","V1","V2"):
        if not tests.get(key):
            continue
        rows=[]
        for t in tests[key]["signals"]:
            a=analyze(d,o,ix[t["entry"]],t["signal"],t.get("exit"))
            if key=="P0.1" and t.get("exit") and abs(a["fixed"]["120"]-t["net"])>1e-8:
                raise ValueError("120-session reconciliation")
            rows.append(a)
        result[key]=rows
    for key,items in (("signals",events),("anchors",anchors)):
        result[key]=[analyze(d,o,ix[e["date"]]+1,e["date"]) for e in items if ix[e["date"]]+1<len(d)]
    return result

def aggregate(rows):
    def describe(entries):
        first=[p["first"]["day"] for p in entries if p["first"]]
        closed=[p for p in entries if p["complete"]]
        def fixed(seq,h):
            values=[p["fixed"][str(h)] for p in seq if str(h) in p["fixed"]]
            return dict(n=len(values),wins=sum(v>0 for v in values),
                        median=median(values) if values else None,average=mean(values) if values else None)
        return dict(n=len(entries),complete=len(closed),ever=len(first),noProfit=sum(not p["first"] for p in closed),
                    pendingNoProfit=sum(not p["first"] and not p["complete"] for p in entries),
                    medianFirst=median(first) if first else None,signals=len(set(p["signal"] for p in entries)),
                    fixed={str(h):fixed(entries,h) for h in HORIZONS},
                    balanced={str(h):fixed(closed,h) for h in HORIZONS},
                    firstBy={str(h):dict(n=sum(p["observed"]>=h for p in entries),
                         wins=sum(p["observed"]>=h and p["first"] is not None and p["first"]["day"]<=h for p in entries)) for h in HORIZONS})
    result={}
    for key in ("P0.1","PE","signals","anchors","V1","V2"):
        data=[p for s in rows for p in s["exits"].get("profit",{}).get(key,[])]
        if data:
            result[key]=describe(data)
            if key=="anchors":
                result[key]["byDate"]={t:describe([p for p in data if p["signal"]==t]) for t in sorted({p["signal"] for p in data})}
    return result
