"""Point-in-time inputs. Never emit security rows to the public directory."""
from collections import defaultdict
from statistics import median, mean
import math, re, datetime as dt
from radar.source import day,query,positive,open_cache,save_cache,UNIVERSE,BENCH,DATE

def constituents(db,code,d):
    hist=db.get("weights",{}).get(code,{})
    lower=day(d,-50)
    cutoff=max((t for t in hist if lower<=t<d),default=None)
    return cutoff,hist.get(cutoff,{})

def reports(db,a,b):
    fields="ts_code,report_date,org_name,quarter,np,create_time"
    seen=set()
    output=defaultdict(list)
    for offset in range(0,60000,3000):
        rows=query("report_rc",dict(start_date=a,end_date=b,limit=3000,offset=offset),fields)
        keys=set()
        for row in rows:
            d=str(row["report_date"])
            if not a<=d<=b:
                raise ValueError("forecast date")
            key=tuple(str(row[k]) for k in fields.split(","))
            keys.add(key)
            s,_,org,q,np,created=key
            t=re.sub(r"\D","",created)[:8]
            if len(t)!=8 or not q.endswith("Q4") or org in ("","None"):
                continue
            try:
                n=float(np)
            except (TypeError,ValueError):
                continue
            if math.isfinite(n):
                output[d].append([s,org,q,n,max(d,t)])
        if keys and keys.issubset(seen):
            raise ValueError("pagination repeated")
        seen.update(keys)
        if len(rows)<3000:
            break
    else:
        raise ValueError("forecast page limit")
    for k in sorted(output):
        db["reports"][k]=output[k]
    print("report window",a,b,len(seen),sum(map(len,output.values())),flush=True)

def broad(db,d):
    rows=query("daily",dict(trade_date=d),"trade_date,ts_code,close,pre_close,amount")
    daily={}
    for r in rows:
        c,p=positive(r["close"]),positive(r["pre_close"])
        if str(r["trade_date"])!=d or r["ts_code"] in daily:
            raise ValueError("daily keys")
        if c and p:
            daily[r["ts_code"]]=[round(c/p-1,9),positive(r["amount"]) or 0]
    if not 3000<len(daily)<6000:
        raise ValueError("market page")
    db["market"][d]=daily

def fill(db,budget=66,fetch_reports=True):
    cal=db["cal"]
    end=cal[-1]
    db.setdefault("reports",{})
    db.setdefault("market",{})
    if fetch_reports:
        a=max(day(end,-215),day(db.get("through",day(end,-215)),-5))
        while a<=end:
            b=min(end,day(a,6))
            try:
                reports(db,a,b)
            except Exception as e:
                print("report_rc stopped",type(e).__name__,flush=True)
                break
            db["through"]=b
            a=day(b,1)
    todo=[d for d in reversed(cal[-260:]) if d not in db["market"]]
    for i,d in enumerate(todo[:budget]):
        try:
            broad(db,d)
        except Exception as e:
            print("market stopped",type(e).__name__,flush=True)
            break
        if i%20==0:
            print("daily count",len(db["market"]),d,flush=True)
    db["market"]={d:r for d,r in db["market"].items() if d>=cal[-260]}
    db["reports"]={d:r for d,r in db["reports"].items() if d>=day(end,-225)}
    save_cache(db)

def consensus(db,d,w):
    # Matched organisations, constant fiscal year. Never use reports before ingestion.
    q=str(int(d[:4])+1)+"Q4"
    def asof(t):
        out={}
        for date in sorted(db.get("reports",{})):
            if not day(t,-120)<=date<t:
                continue
            for s,org,fy,n,known in db["reports"][date]:
                if s in w and fy==q and known<t:
                    out[s,org]=(date,n)
        return out
    now,then=asof(d),asof(day(d,-90))
    pairs=defaultdict(list)
    for k in now.keys() & then.keys():
        if then[k][1]>0 and now[k][0]>=day(d,-90):
            pairs[k[0]].append(now[k][1]/then[k][1]-1)
    vals={s:median(x) for s,x in pairs.items() if len(x)>=2}
    cov=sum(w[s] for s in vals)/100
    forward={}
    caps=db.get("caps",{}).get(d,{})
    for s in w:
        samples=[v[1] for k,v in now.items() if k[0]==s and v[0]>=day(d,-90)]
        if len(samples)>=2 and median(samples)>0 and caps.get(s):
            forward[s]=caps[s]/median(samples)
    weight=sum(w[s] for s in forward)
    fpe=weight/sum(w[s]/v for s,v in forward.items()) if weight>=80 else None
    return dict(fiscal=q,coverage=cov,count=len(vals),forwardPEProxy=fpe,forwardCoverage=weight/100,revision=median(vals.values()) if cov>=.7 and len(vals)>=10 and db.get("through","")>=day(d,-1) else None)

def breadth(db,d,w):
    days=db["cal"]
    i=days.index(d)
    m={**db.get("sample",{}),**db.get("market",{})}
    if not w or not m.get(d):
        return {}
    today=m[d]
    active=[s for s in w if s in today]
    out=dict(coverage=len(active)/len(w))
    if out["coverage"]<.85:
        return out
    out["up"]=mean(today[s][0]>0 for s in active)
    out["equal"]=mean(today[s][0] for s in active)
    total=sum(v[1] for v in today.values()) if d in db.get("market",{}) else None
    out["amountShare"]=sum(today[s][1] for s in active)/total if total else None
    for n in (20,60,250):
        window=days[i-n+1:i+1]
        if len(window)<n or not all(t in m for t in window):
            continue
        above,low=[],[]
        for s in active:
            if not all(s in m[t] for t in window):
                continue
            level=1
            values=[]
            for t in window:
                level*=1+m[t][s][0]
                values.append(level)
            above.append(level>mean(values))
            low.append(level<=min(values))
        out["n"+str(n)]=len(above)
        if len(above)>=.8*len(w):
            out["ma"+str(n)]=mean(above)
            if n==60:
                out["low60"]=mean(low)
    return out

if __name__=="__main__":
    db=open_cache()
    if "cal" not in db:
        from radar.source import refresh
        refresh(db)
    fill(db)
    for code in list(UNIVERSE)[1:]:
        d=db["cal"][-1]
        t,w=constituents(db,code,d)
        print(code,t,len(w),consensus(db,d,w)["count"],breadth(db,d,w).get("n60"))

def environment(db,d,w):
    """Lagged proxies, isolated from the official score ledger."""
    cal=db["cal"]
    j=cal.index(d)
    rates=db.get("rates",{})
    plans=db.get("plans",{})
    out={}
    if j>=21 and cal[j-1] in rates and cal[j-21] in rates:
        change=100*(mean(rates[cal[j-1]])-mean(rates[cal[j-21]]))
        out.update(rateAsOf=cal[j-1],changeBP=change,macro=max(0,min(100,50-change)))
    a,b=day(d,-60),day(d,-30)
    if w and plans.get("from","99999999")<=a and plans.get("through","")>=day(d,-1):
        def share(x,y):
            return sum(w[s] for s in {s for t,s in plans["events"] if x<=t<y and s in w})/100
        old,new=share(a,b),share(b,d)
        out.update(planShare=new,previousShare=old,catalyst=max(0,min(100,50+500*(new-old))))
    return out
