"""Supplement the encrypted market cache with dated constituent windows."""
from datetime import datetime
from radar.source import day, query, positive, UNIVERSE, open_cache, save_cache
from radar.panel import constituents

def pack(db, dates, target):
    # Include historical constituents even when they have since left an index.
    securities=set()
    for code in list(UNIVERSE)[1:]:
        for d in target:
            securities.update(constituents(db,code,d)[1])
    names=sorted(securities)
    if not names or not dates:
        return
    window={d:{} for d in dates}
    size=min(65,5000//len(dates))
    if size<1:
        raise ValueError("window too large")
    for i in range(0,len(names),size):
        group=names[i:i+size]
        rows=query("daily",dict(ts_code=",".join(group),start_date=dates[0],end_date=dates[-1]),
                   "ts_code,trade_date,close,pre_close")
        if len(rows)>len(group)*len(dates) or len(rows)>=6000:
            raise ValueError("oversized page")
        if len(group)>=10 and len({r["ts_code"] for r in rows})<len(group)//2:
            raise ValueError("insufficient symbols")
        for r in rows:
            d,s=str(r["trade_date"]),r["ts_code"]
            if d not in window or s not in group or s in window[d]:
                raise ValueError("invalid symbol or date")
            c,p=positive(r["close"]),positive(r["pre_close"])
            if c and p:
                window[d][s]=[round(c/p-1,9),None]
    if any(len(x)<len(names)*.65 for x in window.values()):
        raise ValueError("thin panel")
    for d,m in window.items():
        db.setdefault("sample",{}).setdefault(d,{}).update(m)
    print("Audit panel",dates[0],dates[-1],len(names),len(window),sum(map(len,window.values())),flush=True)

def context(db):
    end=db["cal"][-1]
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
            db["plans"]={"from":a,"through":day(end,-1),"events":sorted(plans)}
    except Exception as exc:
        print("Audit repurchase unavailable",type(exc).__name__)

def warm(db):
    cal=db["cal"]
    context(db)
    save_cache(db)
    if not db.get("weights"):
        return
    missing=[t for t in cal[-265:] if t not in db.get("market",{}) and t not in db.get("sample",{})]
    spans=[(missing,cal[-265:])]
    for anchor in ("20240924","20250407"):
        j=cal.index(anchor)
        dates=cal[j-66:j+11]
        if not all(t in db.get("sample",{}) for t in dates):
            spans.append((dates,cal[j-6:j+11]))
    for dates,target in spans:
        if not dates:
            continue
        try:
            pack(db,dates,target)
            save_cache(db)
        except Exception as exc:
            print("Audit pack unavailable",type(exc).__name__,flush=True)
            break

if __name__=="__main__":
    db=open_cache()
    if not db.get("cal"):
        from radar.source import refresh
        refresh(db)
    warm(db)
