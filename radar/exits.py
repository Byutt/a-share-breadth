"""Exit research. Future observations are read only by labels and scoring functions."""
from math import comb
from statistics import mean, median
from radar.backtest import COST, HORIZONS, metrics

METHODS=("P0.1","MA60","PE","E008")
LABELS={"P0.1":"持满120日","MA60":"均线策略平仓","PE":"估值策略平仓","E008":"回撤与趋势预警"}

def alarm(c,i):
    if i<59:
        return False
    return (c[i]/max(c[i-59:i+1])<=.92+1e-12
            and c[i]<mean(c[i-19:i+1])
            and c[i-1]<mean(c[i-20:i]))

def alerts(c,start):
    # Only fire on transition. Suppress another event during a 60-session observation.
    last=-60
    out=[]
    for i in range(start-1,len(c)):
        if i-last>=60 and alarm(c,i) and not alarm(c,i-1):
            last=i
            out.append(i)
    return out

def major_peaks(c,start):
    # Ex-post label, never used to place orders.
    result=[]
    for i in range(max(59,start),len(c)-60):
        if result and i-result[-1]<60:
            continue
        if (c[i]>=max(c[i-59:i+1]) and c[i]>max(c[i+1:i+21])
                and min(c[i+1:i+61])/c[i]<=.85+1e-12):
            result.append(i)
    return result

def window(o,c,i,h):
    # Sale at open i, re-enter at close of observation h, including sale day.
    if i+h>len(c):
        return None
    held=c[i+h-1]/o[i]
    edge=(1-COST)**2-held
    return dict(hold=held-1,edge=edge,good=edge>0)

def event(d,o,c,i,entry=None,trade=None):
    x=dict(signal=d[i-1],exit=d[i] if i<len(d) else None,
           entry=d[entry] if entry is not None else None,trade=trade,windows={})
    if i>=len(d):
        return x
    if entry is not None and i>entry:
        top=max(range(entry,i),key=c.__getitem__)
        x.update(tradeHigh=d[top],fromHigh=o[i]/c[top]-1)
    for h in HORIZONS:
        w=window(o,c,i,h)
        if w:
            x["windows"][str(h)]=w
    if "60" in x["windows"]:
        path=c[i:i+60]
        x.update(worst=min(path)/o[i]-1,best=max(path)/o[i]-1)
    return x

def summary(events,h=60):
    obs=[e["windows"][str(h)] for e in events if str(h) in e["windows"]]
    return dict(n=len(obs),pending=len(events)-len(obs),wins=sum(w["good"] for w in obs),
                rate=mean(w["good"] for w in obs) if obs else None,
                meanEdge=mean(w["edge"] for w in obs) if obs else None,
                medianEdge=median(w["edge"] for w in obs) if obs else None)

def peak_row(d,o,c,i,signals):
    bottom=min(range(i+1,i+61),key=c.__getitem__)
    hit={}
    for key,ix in signals.items():
        # First executed sale within 5 days before to 10 days after the peak.
        j=next((j for j in ix if i-5<=j<=i+10 and j<=bottom),None)
        if j is not None:
            hit[key]=dict(date=d[j],lag=j-i,gap=o[j]/c[i]-1,
                          protected=o[j]*(1-COST)**2>c[bottom])
    return dict(date=d[i],low=d[bottom],drop=c[bottom]/c[i]-1,hits=hit,
                hindsight=window(o,c,i+1,60) if o[i+1] else None)

def overlay(d,o,c,start,signals):
    # Standalone index overlay. No overlapping cash periods, re-entry at close on day 60.
    cash,units=1.,0.
    due=None
    nav=[]
    changes=0
    for i in range(start,len(d)):
        if i in signals:
            if units:
                cash=units*o[i]*(1-COST)
                units=0.
                changes+=1
            due=i+59
        elif i==start:
            units=cash*(1-COST)/o[i]
            cash=0.
        if due==i:
            units=cash*(1-COST)/c[i]
            cash=0.
            due=None
            changes+=1
        nav.append(cash+units*c[i])
    return dict(**metrics(nav),changes=changes,inCash=not units)

def audit(d,o,c,start,tests):
    ix={t:i for i,t in enumerate(d)}
    peaks=major_peaks(c,start)
    high=max(range(start,len(c)),key=c.__getitem__)
    res=dict(start=d[start],end=d[-1],high=d[high],highMature=high+60<len(d),
             sinceHigh=c[-1]/c[high]-1,available=bool(tests),rules={})
    signal_dates={}
    if tests:
        res["hold"]={k:tests["hold"][k] for k in ("total","cagr","drawdown","sharpe")}
        res["paired"]=[]
        for key in METHODS:
            test=tests.get(key)
            if key!="E008" and not test:
                continue
            if key=="E008":
                orders=[(i+1,None,None) for i in alerts(c,start)]
            else:
                orders=[(ix[t["exit"]],ix[t["entry"]],t["net"]) for t in test["signals"] if t.get("exit")]
            ev=[event(d,o,c,*args) for args in orders]
            sold=[i for i,_,_ in orders if i<len(d)]
            signal_dates[key]=sold
            # Never let an outcome cross the next split. Embargo 20 observations after boundaries.
            left=ix[test["start"]] if test and test.get("start") else start
            splits=[left,left+(len(d)-left)//2,left+3*(len(d)-left)//4,len(d)]
            samples=[]
            for k,(a,b) in enumerate(zip(splits,splits[1:])):
                a+=20 if k else 0
                samples.append(summary([e for e in ev if e["exit"] and a<=ix[e["exit"]] and ix[e["exit"]]+60<=b]))
            res["rules"][key]=dict(start=d[left],events=ev,summary=summary(ev),splits=samples,
                                    byHorizon={str(h):summary(ev,h) for h in HORIZONS})
        res["overlay"]=overlay(d,o,c,start,set(signal_dates["E008"]))
        # Compare identical entries, changing only the first eligible exit.
        for t in tests["P0.1"]["signals"]:
            if not t.get("exit"):
                continue
            a,b=ix[t["entry"]],ix[t["exit"]]
            j=next((j for j in signal_dates["E008"] if a<j<b),b)
            alt=o[j]/o[a]*(1-COST)**2-1
            res["paired"].append(dict(entry=d[a],scheduled=d[b],actual=d[j],early=j<b,
                                      baseline=t["net"],alternative=alt,delta=alt-t["net"] if j<b else 0.))
        res["always"]= summary([dict(windows={"60":window(o,c,j,60)}) for j in range(start,len(d)-59)])
    # Annual closing highs use only the observed portion of each year. Their
    # performance windows may extend into the next year, never past the cutoff.
    res["highest"]=peak_row(d,o,c,high,signal_dates) if res["highMature"] else {}
    res["years"]=[]
    for year in sorted({t[:4] for t in d[start:]})[-5:]:
        group=[j for j in range(start,len(d)) if d[j][:4]==year]
        j=max(group,key=c.__getitem__)
        row=dict(year=year,start=d[group[0]],end=d[group[-1]],date=d[j],sessions=len(group),
                 mature=j+60<len(d),hits={})
        if row["mature"]:
            row.update(peak_row(d,o,c,j,signal_dates))
        res["years"].append(row)
    res["peaks"]=[peak_row(d,o,c,i,signal_dates) for i in peaks]
    for k,r in res["rules"].items():
        eligible=[p for p in res["peaks"] if p["date"]>=r["start"]]
        r.update(peaks=len(eligible),hits=sum(k in p["hits"] for p in eligible),
                 protected=sum(p["hits"].get(k,{}).get("protected",False) for p in eligible))
    return res

def combine(rows,cal):
    result={}
    for method in METHODS:
        rules=[s["exits"]["rules"][method] for s in rows if method in s.get("exits",{}).get("rules",{})]
        events=[e for r in rules for e in r["events"]]
        by_date={}
        for e in events:
            if "60" in e["windows"]:
                by_date.setdefault(e["exit"],[]).append(e["windows"]["60"]["edge"])
        # One date per disjoint market interval. Covers same-day industry correlation.
        last=-60
        clusters=[]
        for t in sorted(by_date):
            j=cal.index(t)
            if j-last>=60:
                clusters.append(mean(by_date[t]))
                last=j
        n=len(clusters)
        wins=sum(v>0 for v in clusters)
        p=sum(comb(n,k) for k in range(wins,n+1))/(2**n) if n else None
        strict=[s["exits"]["rules"][method] for s in rows if s.get("full") and method in s.get("exits",{}).get("rules",{}) and s["exits"]["rules"][method]["start"]==s["start"]]
        edges=[e["windows"]["60"]["edge"] for e in events if "60" in e["windows"]]
        stress=[]
        for fee in (.0005,.001,.002):
            values=[e+(1-fee)**2-(1-COST)**2 for e in edges]
            stress.append(dict(fee=fee,n=len(values),wins=sum(v>0 for v in values),
                               meanEdge=mean(values) if values else None))
        result[method]=dict(costSensitivity=stress,**summary(events),clusters=n,clusterWins=wins,
                             fullWindow=dict(**summary([e for r in strict for e in r["events"]]),
                                            sectors=len(strict),eligible=sum(r["peaks"] for r in strict),hits=sum(r["hits"] for r in strict)),
                             splits=[dict(n=sum(r["splits"][k]["n"] for r in rules),wins=sum(r["splits"][k]["wins"] for r in rules)) for k in range(3)],
                             signP=p,bonferroni=min(1,p*len(METHODS)) if n else None,
                             eligible=sum(r["peaks"] for r in rules),hits=sum(r["hits"] for r in rules),
                             protected=sum(r["protected"] for r in rules),
                             horizons={str(h):summary(events,h) for h in HORIZONS})
    return result

def annual(rows):
    subset=[s for s in rows if s["exits"]["available"]]
    pairs=[p for s in subset for p in s["exits"]["paired"] if p["early"]]
    def stats(items):
        obs=[p for p in items if p.get("hindsight")]
        return dict(n=len(obs),pending=len(items)-len(obs),wins=sum(p["hindsight"]["good"] for p in obs),
                    hits={k:sum(k in p["hits"] for p in obs) for k in METHODS if k!="PE"})
    return dict(years=stats([p for s in subset for p in s["exits"]["years"]]),
                fullYears=stats([p for s in subset if s["full"] for p in s["exits"]["years"]]),
                peaks=stats([p for s in subset for p in s["exits"]["peaks"]]),
                highest=stats([s["exits"]["highest"] for s in subset]),
                paired=dict(n=len(pairs),improved=sum(t["delta"]>0 for t in pairs)),
                overlays=dict(n=len(subset),smallerDrawdown=sum(s["exits"]["overlay"]["drawdown"]>s["exits"]["hold"]["drawdown"] for s in subset),
                              outperform=sum(s["exits"]["overlay"]["total"]>s["exits"]["hold"]["total"] for s in subset)))

EXIT_VERSION="E008.20261216"
def observe(db,rows,ledger,observed):
    """Freeze genuine alerts separately. Never assign an alert to a past trading date."""
    cal=db["cal"]
    now=cal[-1]
    latest=ledger[now]
    if now>="20261216" and observed[:10].replace("-","")==now and observed[11:16]>="15:00":
        record=latest.setdefault("exitWatch",dict(version=EXIT_VERSION,observed=observed,flags={}))
        if record.get("version")==EXIT_VERSION:
            for s in rows:
                if not s["exits"]["available"]:
                    continue
                events=s["exits"]["rules"]["E008"]["events"]
                flag=bool(events and events[-1]["signal"]==now)
                record["flags"].setdefault(s["code"],flag)
    events=[]
    rejected=0
    for s in rows:
        if not s["exits"]["available"]:
            continue
        code=s["code"]
        dates=cal[cal.index(s["start"]):]
        px=db["prices"][code]
        o=[px[t][0] for t in dates]
        c=[px[t][1] for t in dates]
        last=-60
        for j,t in enumerate(dates):
            rec=ledger.get(t,{}).get("exitWatch",{})
            if t<"20261216" or rec.get("version")!=EXIT_VERSION or not rec.get("flags",{}).get(code):
                continue
            stamp=rec.get("observed","")
            if stamp[:10].replace("-","")!=t or stamp[11:16]<"15:00" or not stamp.endswith("+08:00") or j-last<60:
                rejected+=1
                continue
            last=j
            events.append(dict(code=code,**event(dates,o,c,j+1)))
    return dict(version=EXIT_VERSION,firstEligible="20261216",events=events,rejected=rejected,
                horizons={str(h):summary(events,h) for h in HORIZONS})
