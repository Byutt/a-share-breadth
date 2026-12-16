"""Separate calendar study of the existing revision rules with point-in-time peers."""
from statistics import mean
from radar.factor_lab import prepare,fundamental,flags,live_archive,describe,outcomes,average,VERSION
from radar.source import BENCH,UNIVERSE,day
from radar.panel import constituents
from radar.lab import CODES

RULES=("E001","E004")

def eligible_days(cal,rows):
    # Consecutive requested calendar days, including weekends with no publications.
    valid=set()
    length=0
    previous=None
    for t in sorted(rows):
        length=length+1 if t==previous else 1
        previous=day(t,1)
        if length>=210:
            valid.add(previous)
    return [t for t in cal if t in valid]

def archive_live(db):
    # When an observation ages out of the active window, its dated inputs survive.
    if not db.get("forecastArchive"):
        return
    reports=db["forecastArchive"]["reports"]
    for d,rows in live_archive(db,db["cal"][-1])["reports"].items():
        if d not in reports or d>=day(db["cal"][-1],-7):
            reports[d]=rows

def scan(db,first):
    cal=db["cal"]
    idx={t:i for i,t in enumerate(cal)}
    archive=db.get("forecastArchive",{})
    reports={**archive.get("reports",{}),**live_archive(db,cal[-1])["reports"]}
    dates=eligible_days([t for t in cal if t>=first],reports)
    series={k:[] for k in UNIVERSE if k!=BENCH}
    cache=db.setdefault("rollingRevision",{}).setdefault(VERSION,{})
    groups={k:[] for k in RULES}
    last={}
    valid=[]
    spans=[]
    for d in dates:
        i=idx[d]
        if d not in cache or d==cal[-1]:
            info=prepare(d,{"reports":reports})
            if not info["ready"]:
                continue
            cache[d]={}
            for code in series:
                if d<UNIVERSE[code][1]:
                    continue
                w=constituents(db,code,d)[1]
                f=fundamental(info,w)
                if f["revision"] is not None:
                    cache[d][code]=f["revision"]
        valid.append(d)
        if not spans or idx[spans[-1]["end"]]+1!=i:
            spans.append(dict(start=d,end=d,n=0))
        spans[-1].update(end=d,n=spans[-1]["n"]+1)
        available={}
        cutoff=day(d,-90)
        j=next((k for k in range(i-1,-1,-1) if cal[k]<=cutoff),None)
        for code,r in cache[d].items():
            series[code].append([d,r])
            px=db.get("prices",{}).get(code,{})
            if code not in CODES or not px.get(d) or not px[d][0]:
                continue
            ch=None
            if j is not None and all(t in px for t in cal[j:i+1]) and not any(
                    cal[j]<t<=d for t in db.get("issues",{}).get(code,{}).get("breaks",[])):
                ch=px[d][1]/px[cal[j]][1]-1
            available[code]=flags(r,None,None,ch,None,None)
        def outcome(c):
            return outcomes(db,dict(signal=d,code=c),idx).get("120")
        for key in RULES:
            signals=[c for c,x in available.items() if x[key] and i-last.get((key,c),-120)>=120]
            if not signals:
                continue
            peers=[c for c,x in available.items() if x[key] is False]
            peer_ret=[v["net"] for c in peers if (v:=outcome(c)) is not None]
            for c in signals:
                last[key,c]=i
                v=outcome(c)
                groups[key].append(dict(signal=d,code=c,revision=cache[d][c],result=v,
                                        peers=len(peers),control=average(peer_ret) if len(peer_ret)==len(peers) else None))
    return dict(asof=cal[-1],version=VERSION,spans=spans,days=valid,sessions=len(valid),
                series=series,tests={k:summarize(events,idx) for k,events in groups.items()})

def summarize(events,idx):
    obs=[x for x in events if x["result"] is not None]
    summary=describe([x["result"] for x in obs])
    matched=[x for x in obs if x["control"] is not None]
    groups=[]
    for x in obs:
        if not groups or idx[x["signal"]]-idx[groups[-1][0]["signal"]]>=120:
            groups.append([])
        groups[-1].append(x)
    return dict(events=events,**summary,waves=len(groups),pending=len(events)-len(obs),
                matched=len(matched),difference=average([x["result"]["net"]-x["control"] for x in matched]),
                waveExcess=average([mean(x["result"]["excess"] for x in g) for g in groups]))

def brief(x):
    return dict(version=VERSION,asof=x["asof"],spans=x["spans"],sessions=x["sessions"],
                forward={k:{a:b for a,b in stat.items() if a!="events"} for k,stat in x["forward"]["tests"].items()},
                coverage={k:len(v) for k,v in x["series"].items()},
                tests={k:{a:b for a,b in stat.items() if a!="events"} for k,stat in x["tests"].items()})

def markdown(x,frac):
    lines=["","## 独立日历扫描 · 90 日盈利预测修正","",
           "所用区间为 "+"、".join(a["start"]+" 至 "+a["end"] for a in x["spans"])+"。区间来自定向补录。各板块按 120 日去重，仍有市场相关性。当天达标且未触发同一条件的板块组成对照组。","",
           "|条件|成熟 / 待观察|波次|120日均值|平均超额|最差四分之一均值|有同日对照|减对照收益|",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k,r in x["tests"].items():
        lines.append(f'|{k}|{r["n"]} / {r["pending"]}|{r["waves"]}|{frac(r["net"])}|{frac(r["excess"])}|{frac(r["tail"])}|{r["matched"]}|{frac(r["difference"])}|')
    return "\n".join(lines+["","[逐日修正和事件](study-revisions.json)",""])

def prospective(db,x,ledger,stamp):
    # Only contemporaneous first observations count as forward scans; never backfill.
    from radar.factor_lab import FIRST
    d=x["asof"]
    idx={t:i for i,t in enumerate(db["cal"])}
    if (d>=FIRST and d in x["days"] and stamp[:10].replace("-","")==d
            and stamp[11:16]>="15:00" and stamp.endswith("+08:00")):
        alerts={k:[dict(code=r["code"],revision=r["revision"]) for r in test["events"] if r["signal"]==d]
                for k,test in x["tests"].items()}
        ledger[d].setdefault("revisionWatch",dict(version=VERSION,observed=stamp,alerts=alerts))
    observed=0
    signals={k:[] for k in RULES}
    for t,s in sorted(ledger.items()):
        q=s.get("revisionWatch",{})
        ts=q.get("observed","")
        if not (t>=FIRST and t in idx and q.get("version")==VERSION and ts[:10].replace("-","")==t
                and ts[11:16]>="15:00" and ts.endswith("+08:00")):
            continue
        observed+=1
        for k in RULES:
            for a in q.get("alerts",{}).get(k,[]):
                r=dict(signal=t,**a)
                r["result"]=outcomes(db,r,idx).get("120")
                signals[k].append(r)
    x["forward"]=dict(observed=observed,tests={})
    for k,events in signals.items():
        obs=[e["result"] for e in events if e["result"] is not None]
        x["forward"]["tests"][k]=dict(events=events,pending=len(events)-len(obs),**describe(obs))
