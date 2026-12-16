"""Supplement the encrypted market cache with dated constituent windows."""
from datetime import datetime
from radar.source import day, query, positive, open_cache, save_cache
from radar.panel import broad

def context(db):
    end=db["cal"][-1]
    ready=set()
    rates=db.setdefault("rates",{})
    a=day(max(rates),-8) if rates else day(end,-6*365)
    try:
        rows=query("shibor",dict(start_date=a,end_date=end),"date,1w,3m")
        if len(rows)>=2000:
            raise ValueError("shibor cap")
        hist={}
        for r in rows:
            t=str(r["date"])
            v=[positive(r[k]) for k in ("1w","3m")]
            if not a<=t<=end or t in hist:
                raise ValueError("shibor key")
            if all(v):
                hist[t]=v
        rates.update(hist)
        if end in hist:
            ready.add("rates")
        print("Audit rates",len(rates),min(rates,default=None),max(rates,default=None))
    except Exception as exc:
        print("Audit rates unavailable",type(exc).__name__)
    def proposals(a,b):
        rows=query("repurchase",dict(start_date=a,end_date=b),"ts_code,ann_date,proc")
        if len(rows)>=2000:
            if a>=b:
                raise ValueError("repurchase cap")
            width=(datetime.strptime(b,"%Y%m%d")-datetime.strptime(a,"%Y%m%d")).days
            mid=day(a,width//2)
            return proposals(a,mid)+proposals(day(mid,1),b)
        if any(not a<=str(r["ann_date"])<=b for r in rows):
            raise ValueError("repurchase window")
        return rows
    try:
        a=day(end,-65)
        rows=proposals(a,day(end,-1))
        plans={(str(r["ann_date"]),r["ts_code"]) for r in rows if r["proc"] in ("预案","董事会预案","董事会通过")}
        print("Audit repurchase",len(rows),len(plans),len(set(r["proc"] for r in rows)))
        if rows and plans:
            ready.add("plans")
            db["plans"]={"from":a,"through":day(end,-1),"events":sorted(plans)}
    except Exception as exc:
        print("Audit repurchase unavailable",type(exc).__name__)
    return ready

def warm(db):
    cal=db["cal"]
    ready=context(db)
    save_cache(db)
    if not db.get("weights"):
        raise ValueError("constituent cache unavailable")
    # The relay returned empty pages for comma-separated symbols. Use one
    # complete session at a time and retain the encrypted checkpoints.
    recent=cal[-260:]
    required=set(recent)
    for anchor in ("20240924","20250407"):
        j=cal.index(anchor)
        required.update(cal[j-66:j+11])
    # Windows around all observed pre-2026 P0.1 entry signals. Only for
    # matched diagnostics, never for estimating the unconditional hit rate.
    for signal in ("20220510","20220511","20240208","20240219","20250423"):
        if signal in cal:
            j=cal.index(signal)
            required.update(cal[j-24:j+6])
    todo=sorted(required-set(db.get("market",{}))-set(db.get("sample",{})))
    print("Audit missing sessions",len(todo))
    for j,t in enumerate(todo):
        temp={"market":{}}
        broad(temp,t)
        if t in recent:
            db.setdefault("market",{})[t]=temp["market"][t]
        else:
            db.setdefault("sample",{})[t]={k:[v[0],None] for k,v in temp["market"][t].items()}
        if (j+1)%30==0:
            print("Audit checkpoint",j+1,len(todo),t,flush=True)
            save_cache(db)
    save_cache(db)
    print("Audit historical sessions",len(required),"fetched",len(todo))
    if ready!={"rates","plans"}:
        raise ValueError("Context refresh incomplete")
    
if __name__=="__main__":
    db=open_cache()
    if not db.get("cal"):
        from radar.source import refresh
        refresh(db)
    warm(db)
