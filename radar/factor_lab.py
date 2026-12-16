"""Historical as-of diagnostics for pre-existing hypotheses. No rule edits or promotions."""
from collections import defaultdict
from statistics import median,mean
from math import ceil,fsum,isclose
from radar.source import BENCH,day
from radar.panel import constituents,breadth
from radar.backtest import COST
from radar.lab import ANCHORS,CODES,net,sign_test

VERSION="factors.20261216.1"
FIRST="20261216"
RULES={"E001":(120,"tail",False),"E002":(60,"excess",True),
       "E003":(20,"drawdown",False),"E004":(120,"excess",True),
       "E005":(240,"drawdown",True)}
NAMES={"E001":"盈利大幅下修","E002":"宽度快速回升","E003":"等权落后指数",
       "E004":"价格下跌、盈利上调","E005":"盈利下调后估值仍可消化"}

def prepare(d,archive):
    """Exactly [d-210,d); two disjoint information cutoffs with the same FY."""
    quarter=str(int(d[:4])+1)+"Q4"
    reports=archive.get("reports",{})
    days=[day(d,i) for i in range(-210,0)]
    cutoff=days[120]
    fresh=defaultdict(list)
    old=defaultdict(list)
    gap=streak=0
    missing=0
    late=0
    for t in days:
        rows=reports.get(t,[])
        if t not in reports:
            missing+=1
        streak=0 if rows else streak+1
        gap=max(gap,streak)
        same=defaultdict(set)
        for s,org,fy,n,known in rows:
            if fy!=quarter:
                continue
            if known>=(cutoff if t<cutoff else d):
                late+=1
                continue
            same[s,org].add(n)
        selected=old if t<cutoff else fresh
        for k,v in same.items():
            selected[k].append(median(v))
    pairs=defaultdict(list)
    estimates=defaultdict(list)
    for k in sorted(fresh):
        s=k[0]
        n=fresh[k][-1]
        estimates[s].append(n)
        if k in old and old[k][-1]>0:
            pairs[s].append(n/old[k][-1]-1)
    return dict(fiscal=quarter,missingDays=missing,longestGap=gap,excludedLate=late,ready=missing==0 and gap<21,
                revisions={k:median(v) for k,v in pairs.items() if len(v)>=2},
                earnings={k:median(v) for k,v in estimates.items() if len(v)>=2 and median(v)>0},
                caps=archive.get("caps",{}).get(d,{}),ttm=archive.get("ttm",{}).get(d,{}))

def fundamental(info,w):
    vals={s:v for s,v in info["revisions"].items() if s in w}
    cov=fsum(w[s] for s in vals)
    reliable=info["ready"] and cov>=70-1e-8 and len(vals)>=10
    keep=[s for s in w if s in info["earnings"] and info["caps"].get(s,0) and info["ttm"].get(s,0)]
    mass=fsum(w[s] for s in keep)
    trailing=forward=None
    if info["ready"] and mass>=80-1e-8:
        trailing=mass/fsum(w[s]/info["ttm"][s] for s in keep)
        forward=mass/fsum(w[s]*info["earnings"][s]/info["caps"][s] for s in keep)
    return dict(fiscal=info["fiscal"],revision=median(vals.values()) if reliable else None,
                pairs=len(vals),matchedWeight=cov/100,peWeight=mass/100,peCount=len(keep),
                trailing=trailing,forward=forward,stress=forward/.8 if forward else None,
                forecastReady=info["ready"])

def flags(rev,delta,spread,change,stress,trailing):
    return dict(E001=rev<=-.10+1e-12 if rev is not None else None,
                E002=delta>=.15-1e-12 if delta is not None else None,
                E003=spread<=-.01+1e-12 if spread is not None else None,
                E004=change<0 and rev>0 if None not in (rev,change) else None,
                E005=(stress<=trailing or isclose(stress,trailing,rel_tol=1e-12)) if None not in (stress,trailing) else None)

def snapshot(db,code,i,info):
    cal=db["cal"]
    d=cal[i]
    px=db["prices"][code]
    cutoff,w=constituents(db,code,d)
    f=fundamental(info,w)
    br=breadth(db,d,w)
    t=cal[i-5] if i>=5 else None
    prev=breadth(db,t,constituents(db,code,t)[1]) if t else {}
    delta=br["ma20"]-prev["ma20"] if "ma20" in br and "ma20" in prev else None
    spread=None
    if i and "equal" in br and px.get(cal[i-1]):
        spread=br["equal"]-(px[d][1]/px[cal[i-1]][1]-1)
    a=day(d,-90)
    j=next((k for k in range(i-1,-1,-1) if cal[k]<=a),None)
    change=None
    if j is not None and all(t in px for t in cal[j:i+1]) and not any(
            cal[j]<v<=d for v in db.get("issues",{}).get(code,{}).get("breaks",[])):
        change=px[d][1]/px[cal[j]][1]-1
    return dict(code=code,signal=d,weightAsOf=cutoff,ma20=br.get("ma20"),delta=delta,spread=spread,
                price90=change,flags=flags(f["revision"],delta,spread,change,f["stress"],f["trailing"]),**f)

def outcomes(db,row,idx):
    px=db["prices"].get(row["code"],{})
    bm=db["prices"].get(BENCH,{})
    d=row["signal"]
    cal=db["cal"]
    i=idx[d]+1
    result={}
    for h in (20,60,120,240):
        if i+h>=len(cal):
            continue
        a,z=cal[i],cal[i+h]
        if any(a<k<=z for c in (row["code"],BENCH)
               for k in db.get("issues",{}).get(c,{}).get("breaks",[])):
            continue
        v,b=net(px,a,z),net(bm,a,z)
        if v is None or b is None or any(t not in px for t in cal[i:i+h]):
            continue
        peak=1.
        draw=0.
        for t in cal[i:i+h]:
            mark=px[t][1]/px[a][0]*(1-COST)
            peak=max(peak,mark)
            draw=min(draw,mark/peak-1)
        draw=min(draw,(1+v)/peak-1)
        result[str(h)]=dict(net=v,excess=v-b,drawdown=draw,exit=z)
    return result

def average(x):
    return mean(x) if x else None

def describe(vals):
    returns=[v["net"] for v in vals]
    return dict(n=len(vals),wins=sum(n>0 for n in returns),net=average(returns),
                tail=average(sorted(returns)[:ceil(len(returns)/4)]),
                excess=average([v["excess"] for v in vals]),
                drawdown=average([v["drawdown"] for v in vals]))

def compare(rows,idx,key):
    h,metric,required=RULES[key]
    matured=[r for r in rows if str(h) in r["outcomes"]]
    eligible=sorted([r for r in matured if r["flags"][key] is not None],key=lambda r:r["signal"])
    def view(state):
        return describe([r["outcomes"][str(h)] for r in eligible if r["flags"][key]==state])
    yes,no=view(True),view(False)
    waves=[]
    for r in eligible:
        if not waves or idx[r["signal"]]-idx[waves[-1][0]["signal"]]>=h:
            waves.append([])
        waves[-1].append(r)
    def aggregate(group):
        vals=[r["outcomes"][str(h)]["net"] for r in group]
        sel=[v if r["flags"][key]==required else 0. for r,v in zip(group,vals)]
        return dict(first=group[0]["signal"],n=len(group),original=mean(vals),screened=mean(sel),
                    gain=mean(sel)-mean(vals))
    blocks=list(map(aggregate,waves))
    same=aggregate(eligible) if eligible else {}
    effects=[w["gain"] for w in blocks]
    test=sign_test(effects)
    test["adjusted"]=min(1,5*test["p"]) if test["p"] is not None else None
    return dict(key=key,name=NAMES[key],h=h,metric=metric,passWhen=required,
                total=len(rows),pending=len(rows)-len(matured),missing=len(matured)-len(eligible),
                comparable=len(eligible),yes=yes,no=no,waves=len(blocks),
                original=same.get("original"),screened=same.get("screened"),waveGain=average(effects),
                test=test,blocks=blocks,contrast=bool(yes["n"] and no["n"]))

def live_archive(db,d):
    days=[day(d,k) for k in range(-210,0)]
    reports=db.get("reports",{})
    a=max(day(d,-215),min(reports,default="99999999"))
    return dict(reports={t:reports.get(t,[]) for t in days if a<=t<=db.get("through","")},
                caps=db.get("caps",{}),ttm=db.get("ttm",{}))

def evaluate(db,research,ledger,stamp):
    cal=db["cal"]
    d=cal[-1]
    idx={t:i for i,t in enumerate(cal)}
    archive=db.get("forecastArchive",{})
    cache={}
    def get(code,t):
        if t not in cache:
            cache[t]=prepare(t,live_archive(db,t) if t==d else archive)
        return snapshot(db,code,idx[t],cache[t])
    today={code:get(code,d) for code in (*CODES,"931688.CSI") if d in db["prices"].get(code,{})}
    if d>=FIRST and stamp[:10].replace("-","")==d and stamp[11:16]>="15:00" and stamp.endswith("+08:00"):
        rec=ledger[d].get("entryWatch",{})
        if rec.get("observed")==stamp:
            ledger[d].setdefault("factorWatch",dict(version=VERSION,observed=stamp,
                    rows=[today[c] for c in rec.get("candidates",[]) if c in today]))
    records={}
    for t,slot in ledger.items():
        rec=slot.get("factorWatch",{})
        ts=rec.get("observed","")
        if (rec.get("version")==VERSION and t>=FIRST and t in idx and ts[:10].replace("-","")==t
                and ts[11:16]>="15:00" and ts.endswith("+08:00")):
            for row in rec["rows"]:
                if t==row["signal"]:
                    records[row["code"],t]=row
    def finish(row):
        return dict(**row,outcomes=outcomes(db,row,idx))
    history=[]
    for e in research["entries"]:
        k=e["code"],e["signal"]
        row=finish(records.get(k) or get(*k))
        for h,v in row["outcomes"].items():
            if h in e["windows"] and abs(e["windows"][h]["original"]-v["net"])>1e-9:
                raise ValueError("Entry return mismatch")
        history.append(row)
    anchors=[finish(get(code,t)) for t in ANCHORS if t in idx for code in CODES
             if db["prices"].get(code,{}).get(t)]
    live=[finish(r) for r in records.values()]
    def table(rows):
        return {k:compare(rows,idx,k) for k in RULES}
    meta={t:{k:v[k] for k in ("fiscal","ready","missingDays","longestGap","excludedLate")} for t,v in cache.items()}
    return dict(asof=d,version=VERSION,promote=False,checks=meta,entries=history,anchors=anchors,
                current=today,tests=table(history),forward=dict(entries=live,tests=table(live)))

def brief(data):
    def view(x):
        return {k:v for k,v in x.items() if k!="blocks"}
    return dict(version=VERSION,promote=False,asof=data["asof"],
            sample=len(data["entries"]),tests={k:view(r) for k,r in data["tests"].items()},
            forward={k:r["comparable"] for k,r in data["forward"]["tests"].items()})

def markdown(data,frac):
    from radar.source import UNIVERSE
    out=["","## 信号日因子检验 · "+VERSION,"",
         "仅使用截至信号日可还原的信息，缺数剔除。跳过交易按现金计。E001、E003 触发后避开，其余要求条件成立。分波使用各自主期限。历史已查看，禁止据此晋级。","",
         "|实验|期限|有数据且成熟|缺数 / 未成熟|触发 / 未触发|原均值|筛选后均值|按波次收益差|",
         "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k,x in data["tests"].items():
        out.append(f'|{k} {x["name"]}|{x["h"]}|{x["comparable"]}|{x["missing"]} / {x["pending"]}|{x["yes"]["n"]} / {x["no"]["n"]}|{frac(x["original"])}|{frac(x["screened"])}|{frac(x["waveGain"])}|')
    for group,title in (("entries","P0.1 入场"),("anchors","指定窗口 · 仅作独立对照")):
        out.extend(["","### "+title,"","|信号日|板块|预测匹配权重|90日盈利修正|MA20宽度五日变化|同篮子 PE-TTM / 远期 / 压力|60日净收益|120日净收益|","|---|---|---:|---:|---:|---:|---:|---:|"])
        for r in data[group]:
            multiples=" / ".join("—" if r[k] is None else f"{r[k]:.1f}" for k in ("trailing","forward","stress"))
            out.append("|"+"|".join([r["signal"],UNIVERSE[r["code"]][0],frac(r["matchedWeight"]),frac(r["revision"]),frac(r["delta"]),multiples]+[frac(r["outcomes"].get(h,{}).get("net")) for h in ("60","120")])+"|")
    out.extend(["","[检验及覆盖明细](study-factors.json) · [实验定义](../radar/README.md)",""])
    return "\n".join(out)
