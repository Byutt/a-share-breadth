"""Matched entry diagnostics and a separate, timestamped challenger ledger."""
from collections import defaultdict
from statistics import mean,median
from math import comb
from radar.backtest import COST
from radar.panel import breadth,constituents
from radar.source import UNIVERSE,BENCH

VERSION="entry.20261216.1"
START="20261216"
ANCHORS=("20240924","20250407")
CODES=tuple(k for k in UNIVERSE if k not in (BENCH,"931688.CSI"))
PERIODS=(20,60,120,240)

def net(px,a,b):
    if not px.get(a) or not px.get(b) or not px[a][0] or not px[b][0]:
        return None
    return px[b][0]/px[a][0]*(1-COST)**2-1

def confirm(px,bench,t,s):
    return px[s][1]>px[t][1] and px[s][1]/px[t][1]>bench[s][1]/bench[t][1]

def trial(db,code,i,decision=None):
    cal=db["cal"]
    px,bm=db["prices"][code],db["prices"][BENCH]
    t=cal[i]
    row=dict(code=code,signal=t,entry=cal[i+1] if i+1<len(cal) else None,
             confirm=None,passed=None,width=[],windows={})
    for j in (i-5,i,i+5):
        if 0<=j<len(cal):
            d=cal[j]
            row["width"].append(breadth(db,d,constituents(db,code,d)[1]).get("ma20"))
        else:
            row["width"].append(None)
    if i+5>=len(cal) or not px.get(t) or not px.get(cal[i+5]):
        return row
    s=cal[i+5]
    passed=confirm(px,bm,t,s) if decision is None else decision
    row.update(confirm=s,passed=passed,delayedEntry=cal[i+6] if passed and i+6<len(cal) else None)
    for h in PERIODS:
        if i+1+h>=len(cal):
            continue
        a,b,z=cal[i+1],cal[i+6],cal[i+1+h]
        original,delay,base=net(px,a,z),net(px,b,z),net(bm,a,z)
        if None in (original,delay,base):
            continue
        selected=delay if passed else 0.
        row["windows"][str(h)]=dict(original=original,market=base,relative=original-base,
            delay=delay,selected=selected,gain=selected-original,filterGain=selected-delay)
    return row

def avg(x):
    return mean(x) if x else None

def sign_test(values):
    nonzero=[x for x in values if abs(x)>1e-10]
    n=len(nonzero)
    k=sum(x>0 for x in nonzero)
    p=sum(comb(n,i) for i in range(k,n+1))/2**n if n else None
    return dict(n=n,positive=k,p=p,adjusted=min(1,3*p) if p is not None else None)

def paired(rows,cal,h=20):
    obs=[r for r in rows if str(h) in r["windows"]]
    obs.sort(key=lambda r:r["signal"])
    waves=[]
    index={t:j for j,t in enumerate(cal)}
    keys=("original","market","relative","delay","selected","gain","filterGain")
    for r in obs:
        if not waves or index[r["signal"]]-index[waves[-1][0]["signal"]]>=h:
            waves.append([])
        waves[-1].append(r)
    def stats(group):
        vals=[r["windows"][str(h)] for r in group]
        return dict(n=len(group),wins=sum(v["original"]>0 for v in vals),
            passed=sum(r["passed"] for r in group),
            avoided=sum(not r["passed"] and r["windows"][str(h)]["original"]<0 for r in group),
            missed=sum(not r["passed"] and r["windows"][str(h)]["original"]>0 for r in group),
            **{k:avg([v[k] for v in vals]) for k in keys})
    profiles=[dict(first=g[0]["signal"],last=g[-1]["signal"],**stats(g)) for g in waves]
    group={k:avg([v[k] for v in profiles]) for k in keys}
    group.update(n=len(waves),vsOriginal=sign_test([x["gain"] for x in profiles]),
                 vsDelay=sign_test([x["filterGain"] for x in profiles]))
    # Remove one whole market wave at a time, keeping original group boundaries.
    omitted=[]
    if len(profiles)>1:
        for i,g in enumerate(profiles):
            other=profiles[:i]+profiles[i+1:]
            omitted.append(dict(first=g["first"],gain=mean(x["gain"] for x in other),
                                filterGain=mean(x["filterGain"] for x in other)))
    group["omitWave"]=omitted
    return dict(**stats(obs),pending=len(rows)-len(obs),dates=len(set(r["signal"] for r in obs)),
                wave=group,groups=profiles)

def membership(db):
    # A series enters only after 60 complete sessions following launch.
    cal=db["cal"]
    signals=defaultdict(dict)
    for code in CODES:
        px=db["prices"].get(code,{})
        breaks=set(db.get("issues",{}).get(code,{}).get("breaks",[]))
        history=[]
        for t in cal:
            if t<UNIVERSE[code][1] or not px.get(t) or not px[t][0] or t in breaks:
                history=[]
            if t<UNIVERSE[code][1] or not px.get(t) or not px[t][0]:
                continue
            history.append(px[t][1])
            if len(history)>=56:
                signals[t][code]=history[-1]*20>sum(history[-20:])
    return signals

def trigger(db,flags,j):
    cal=db["cal"]
    bm=db["prices"][BENCH]
    if j<5 or not bm.get(cal[j]) or not bm.get(cal[j-1]):
        return None
    group=[flags.get(t,{}) for t in cal[j-5:j+1]]
    codes=sorted(set.intersection(*(set(r) for r in group)))
    if len(codes)<6:
        return None
    levels=[mean(r[k] for k in codes) for r in group]
    low,now=min(levels[:-1]),levels[-1]
    raw=low<=.25 and now-low>=.25-1e-12 and bm[cal[j]][1]>bm[cal[j-1]][1]
    return dict(codes=codes,low=low,level=now,raw=raw)

def basket(db,j,codes):
    cal=db["cal"]
    if j+61>=len(cal):
        return None
    a,b=cal[j+1],cal[j+61]
    def complete(code):
        if any(a<t<=b for t in db.get("issues",{}).get(code,{}).get("breaks",[])):
            return None
        return net(db["prices"][code],a,b)
    base=complete(BENCH)
    values=[complete(code) for code in codes]
    if not values or base is None or None in values:
        return None
    v=mean(values)
    return dict(entry=a,exit=b,net=v,market=base,excess=v-base)

def performance(events):
    obs=[e["result"] for e in events if e.get("result")]
    return dict(n=len(obs),pending=len(events)-len(obs),wins=sum(v["net"]>0 for v in obs),
                beat=sum(v["excess"]>0 for v in obs),
                median=median(v["net"] for v in obs) if obs else None,
                net=avg([v["net"] for v in obs]),excess=avg([v["excess"] for v in obs]),
                test=sign_test([v["excess"] for v in obs]))

def reversal(db,first):
    cal=db["cal"]
    marks={t:cal.index(t) for t in ANCHORS if t in cal}
    audit={t:dict(firstRaw=None,signal=None,lag=None) for t in marks}
    flags=membership(db)
    last=-60
    events=[]
    background=[]
    today=None
    for j,t in enumerate(cal):
        if t<"20211215":
            continue
        x=trigger(db,flags,j)
        if not x:
            continue
        prior=last
        accepted=x["raw"] and j-last>=60
        if accepted:
            last=j
        if j==len(cal)-1:
            today=dict(**x,signal=t,accepted=accepted)
        if t<first:
            continue
        v=basket(db,j,x["codes"])
        if v:
            background.append(dict(result=v))
        if not x["raw"]:
            continue
        for m,k in marks.items():
            if 0<=j-k<=10:
                if not audit[m]["firstRaw"]:
                    audit[m]["firstRaw"]=t
                    if not accepted:
                        audit[m].update(blockedBy=cal[prior],gap=j-prior,
                                        alreadyHeld=prior+1<=k<=prior+60)
                if accepted and not audit[m]["signal"]:
                    audit[m].update(signal=t,lag=j-k)
        if accepted:
            events.append(dict(**x,signal=t,result=v,near=any(abs(j-k)<=60 for k in marks.values())))
    bg=performance(background)
    bg.pop("test")  # overlapping daily windows are not independent trials
    return dict(events=events,anchors=audit,summary=performance(events),today=today,
                outside=performance([v for v in events if not v["near"]]),background=bg)

def forward(db,ledger,now,sectors,today):
    cal=db["cal"]
    d=cal[-1]
    index={t:j for j,t in enumerate(cal)}
    def record(t):
        rec=ledger.get(t,{}).get("entryWatch",{})
        stamp=rec.get("observed","")
        if (rec.get("version")==VERSION and stamp[:10].replace("-","")==t and
                stamp[11:16]>="15:00" and stamp.endswith("+08:00") and t>=START):
            return rec
        return {}
    if d>=START and now[:10].replace("-","")==d and now[11:16]>="15:00" and "entryWatch" not in ledger[d]:
        candidates=[]
        for s in sectors:
            if "tests" in s and s["price"]["signal"] and not s["tests"]["P0.1"]["position"]:
                candidates.append(s["code"])
        decisions={}
        if len(cal)>=6:
            t=cal[-6]
            for code in record(t).get("candidates",[]):
                p=db["prices"].get(code,{})
                if p.get(t) and p.get(d):
                    decisions[code]=confirm(p,db["prices"][BENCH],t,d)
        ledger[d]["entryWatch"]=dict(version=VERSION,observed=now,candidates=candidates,
            decisions=decisions,basket=today["codes"] if today and today["accepted"] else [])
    paired_rows=[]
    cross=[]
    skipped=waiting=0
    for t in sorted(ledger):
        if t not in index:
            continue
        rec=record(t)
        j=index[t]
        for code in rec.get("candidates",[]):
            if j+5>=len(cal):
                waiting+=1
                continue
            choice=record(cal[j+5]).get("decisions",{}).get(code)
            if choice is None:
                skipped+=1
                continue
            paired_rows.append(trial(db,code,j,choice))
        if rec.get("basket"):
            cross.append(dict(signal=t,result=basket(db,j,rec["basket"])))
    return dict(since=START,waiting=waiting,missingConfirm=skipped,
                E009=paired(paired_rows,cal),E010=performance(cross),rows=paired_rows,events=cross)

def evaluate(db,sectors,ledger,now,first):
    cal=db["cal"]
    trades=[]
    for s in sectors:
        for e in s.get("tests",{}).get("P0.1",{}).get("signals",[]):
            row=trial(db,s["code"],cal.index(e["signal"]))
            trades.append(row)
    trades.sort(key=lambda r:r["signal"])
    by_year={year:paired([r for r in trades if (r["signal"]<"20260101")==prior],cal)
             for year,prior in (("before2026",True),("since2026",False))}
    e9={str(h):paired(trades,cal,h) for h in PERIODS}
    e10=reversal(db,first)
    live=forward(db,ledger,now,sectors,e10["today"])
    return dict(asof=cal[-1],version=VERSION,eligibleFrom=first,promote=False,entries=trades,
                cohorts=by_year,E009=e9,E010=e10,forward=live)

def brief(lab):
    matched=lab["E009"]["20"]
    cr=lab["E010"]
    live=lab["forward"]
    return dict(asof=lab["asof"],version=VERSION,promote=False,
                E009=dict(trades=matched["n"],dates=matched["dates"],wave=matched["wave"],
                          passed=matched["passed"],avoided=matched["avoided"],missed=matched["missed"]),
                E010={k:cr[k] for k in ("summary","outside","background","anchors","today")},
                forward=dict(E009=live["E009"]["wave"],E010=live["E010"],
                             missingConfirm=live["missingConfirm"],waiting=live["waiting"]))

def markdown(lab,frac):
    out=["","## 入场实验 · "+VERSION,"",
         "两条规则独立试算，均不晋级。成本单边 0.1%，信号在收盘确认，模拟交易在后续开盘执行。","","### E009 · 确认五日再入场","","原信号后第 5 日收盘上涨且跑赢沪深300，才在第 6 日开盘模拟入场。未通过的资金留现金。三种方案均按原入场日后第 20 日开盘结算。下表为逐笔均值，末行为按 20 日分波后等权均值。","","|期间|样本|原策略|沪深300|板块减基准|一律等五日|确认后入场|","|---|---:|---:|---:|---:|---:|---:|"]
    x=lab["E009"]["20"]
    for title,s in (("2026年前",lab["cohorts"]["before2026"]),("2026年起",lab["cohorts"]["since2026"]),("全部入场",x),("按波次",x["wave"])):
        out.append("|"+"|".join([title,str(s["n"])]+[frac(s[k]) for k in ("original","market","relative","delay","selected")])+"|")
    out.extend(["",f'通过 {x["passed"]} 笔，跳过原本亏损 {x["avoided"]} 笔，跳过原本盈利 {x["missed"]} 笔。历史切片已被查看。',"",
                "|信号|板块|MA20宽度 前5日 / 当日 / 后5日|确认|原20日|沪深300|确认方案|","|---|---|---|---|---:|---:|---:|"])
    for r in lab["entries"]:
        w=r["windows"].get("20",{})
        out.append("|"+"|".join([r["signal"],UNIVERSE[r["code"]][0]," / ".join(map(frac,r["width"])),{None:"待确认",True:"通过",False:"跳过"}[r["passed"]]]+[frac(w.get(k)) for k in ("original","market","selected")])+"|")
    out.extend(["","### 持有期与单波影响","","下面使用各期限自己的成熟样本与波次，不能直接用不同样本挑选持有期。","","|交易日|笔数 / 波次|原策略|等待五日|五日确认|确认减原策略|确认减等待|","|---|---|---:|---:|---:|---:|---:|"])
    for h,trial_set in lab["E009"].items():
        w=trial_set["wave"]
        out.append("|"+"|".join([h,str(trial_set["n"])+" / "+str(w["n"])]+[frac(w[k]) for k in ("original","delay","selected","gain","filterGain")])+"|")
    out.extend(["","|20 日逐次排除的波次起点|剩余平均确认减原策略|剩余平均确认减等待|","|---|---:|---:|"])
    for item in x["wave"]["omitWave"]:
        out.append("|"+"|".join([item["first"],frac(item["gain"]),frac(item["filterGain"])])+"|")
    y=lab["E010"]
    out.extend(["","### E010 · 多板块同步修复","","过去五日站上 MA20 的指数比例最低不超过 25%，当日回升至少 25 个百分点且沪深300上涨。等资金模拟买入全部合格指数，持有 60 日。背景样本大量重叠，仅作描述。","","|分组|成熟|盈利|跑赢沪深300|平均收益|平均超额|","|---|---:|---:|---:|---:|---:|"])
    for title,k in (("全部信号","summary"),("剔除指定日期前后60日","outside"),("所有可观察时点","background")):
        s=y[k]
        out.append(f'|{title}|{s["n"]}|{s["wins"]}|{s["beat"]}|{frac(s["net"])}|{frac(s["excess"])}|')
    for t,s in y["anchors"].items():
        out.extend(["",t+" 起十个交易日内，首次满足条件 "+(s["firstRaw"] or "—")+"，通过冷却期的首次信号 "+(s["signal"] or "—")+"。"])
        if s.get("blockedBy"):
            out.append(f'首次条件距上次信号 {s["blockedBy"]} 仅 {s["gap"]} 个交易日，仍在 60 日冷却期。')
    out.extend(["","[逐笔实验数据](study-lab.json) · [预先记录的规则](../radar/README.md)",""])
    return "\n".join(out)
