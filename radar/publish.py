"""Generate explicitly selected research aggregates. Never export the input cache."""
import datetime as dt
import os, json
from pathlib import Path
from statistics import mean
from radar.source import daily,CN, UNIVERSE, BENCH, day, open_cache, refresh, save_cache
from radar.backtest import forward,split_diagnostics,simulate, snapshot, rank, validation, outcomes, dip
from radar.profit import study as profit_study, aggregate as profit_aggregate
from radar.exits import audit as exit_audit, combine, annual, observe
from radar.panel import environment, constituents, breadth, consensus, fill
from radar.extra import extended,extras
from radar.models import VERSION, WEIGHTS, EXPERIMENTS, factors

ROOT=Path("data")
OUT=ROOT/"radar.json"

def sector(db,code,first,ledger=None):
    name,live=UNIVERSE[code]
    cal=db["cal"]
    latest=cal[-1]
    p=db.get("prices",{}).get(code,{})
    bench=db["prices"][BENCH]
    issues=db["issues"]
    if code not in issues or latest not in p or latest not in bench:
        return dict(name=name,code=code,live=live,error="行情缺失或尚未更新")
    cuts=set(issues[code]["breaks"]+issues[BENCH]["breaks"])
    dates=[]
    for d in reversed(cal):
        if d<live or d not in p or d not in bench:
            break
        dates.append(d)
        if d in cuts:
            break
    dates.reverse()
    if len(dates)<121:
        return dict(name=name,code=code,live=live,error="连续历史少于121日",sessions=len(dates))
    o=[p[d][0] for d in dates]
    c=[p[d][1] for d in dates]
    b=[bench[d][1] for d in dates]
    bo=[bench[d][0] for d in dates]
    i=len(dates)-1
    start=next(k for k,d in enumerate(dates) if k>=60 and d>=first)
    val=db.get("basic",{}).get(code,{})
    vdays=[t for t in cal if t>=live]
    offset=len(vdays)-len(dates)
    pe=[rank(vdays,val,j+offset,3,1) for j in range(len(dates))]
    snap=snapshot(c,b,i)
    snap.update(pe3=pe[-1],pb3=rank(vdays,val,i+offset,3,2),pe5=rank(vdays,val,i+offset,5,1),pb5=rank(vdays,val,i+offset,5,2))
    t,w=constituents(db,code,latest)
    br=breadth(db,latest,w)
    prev=breadth(db,dates[-6],constituents(db,code,dates[-6])[1])
    if "ma20" in br and "ma20" in prev:
        br["delta5"]=br["ma20"]-prev["ma20"]
    if "equal" in br:
        br["gap"]=br["equal"]-(c[-1]/c[-2]-1)
    earn=consensus(db,latest,w)
    research=factors(snap,br,earn)
    research["extra"]=extras(db,code,w,latest)
    ctx=environment(db,latest,w)
    research["context"]=ctx
    if "macro" in ctx and "catalyst" in ctx:
        proxy=factors(snap,br,earn,ctx["macro"],ctx["catalyst"])["models"]["V2"]
        if proxy["coverage"]==100:
            ctx["shadowV2"]=proxy["score"]
    only=any(v is None for v in o[start:])
    if only:
        research["exits"]=exit_audit(dates,o,c,start,{})
        return dict(name=name,code=code,live=live,fromDate=dates[0],start=dates[start],end=latest,
                    sessions=len(dates)-start,full=False,gaps=len(issues[code]["gaps"]),
                    breaks=len(issues[code]["breaks"]),valuationDays=len(val),
                    weightDates=len(db.get("weights",{}).get(code,{})),weightAsOf=t,members=len(w),
                    price=snap,breadth=br,earnings=earn,**research,
                    unavailable="仅有收盘数据，不能模拟次日开盘交易")
    tests={key:simulate(dates,o,c,b,start,key,pe) for key in ("P0.1","hold","dca","MA60","PE","V1","V2")}
    if not tests["PE"] and pe[-1]!=None:
        k=max(start,max((j+2 for j in range(start-1,i) if pe[j] is None),default=start))
        if len(dates)-k>=60:
            tests["PE"]=simulate(dates,o,c,b,k,"PE",pe)
            tests["PE"]["start"]=dates[k]
    for model in WEIGHTS:
        tests[model]=forward(dates,o,c,b,code,ledger or {},VERSION,model)
    tests["CSI300"]=simulate(dates,bo,b,b,start,"hold")
    for v in tests.values():
        if v:
            v["excess"]=v["total"]-(tests["CSI300"]["total"] if not v.get("start") else simulate(dates,bo,b,b,dates.index(v["start"]),"hold")["total"])
    research["exits"]=exit_audit(dates,o,c,start,tests)
    old=simulate(dates,o,c,b,60,"P0.1")
    sensitivity=[]
    for fee,h in ((.0005,120),(.002,120),(.001,60),(.001,240)):
        s=simulate(dates,o,c,b,start,"P0.1",cost=fee,hold=h)
        sensitivity.append([fee,h,s["total"],s["drawdown"]])
    marks=[outcomes(dates,o,c,b,dates.index(d),bo) for d in ("20240924","20250407") if d in dates and dates.index(d)>=60]
    events=[]
    last=-100
    for j in range(start,len(dates)):
        if dip(c,b,j) and j-last>=20:
            events.append(outcomes(dates,o,c,b,j,bo))
            last=j
    research["exits"]["profit"]=profit_study(dates,o,tests,events,marks)
    hist=db.get("weights",{}).get(code,{})
    return dict(name=name,code=code,live=live,fromDate=dates[0],start=dates[start],end=latest,
                sessions=len(dates)-start,full=dates[start]==next(d for d in cal if d>=first),
                gaps=len(issues[code]["gaps"]),breaks=len(issues[code]["breaks"]),
                valuationDays=len(val),weightDates=len(hist),weightFrom=min(hist,default=None),weightAsOf=t,members=len(w),
                price=snap,breadth=br,earnings=earn,**research,tests=tests,
                historyTest=dict(start=dates[60],net=old["total"],dd=old["drawdown"],entries=old["entries"]),
                audit=split_diagnostics(dates,o,c,b,start),folds=validation(dates,o,c,b,start),sensitivity=sensitivity,events=events,anchors=marks,
                percentiles=[[dates[k],round(pe[k],4) if pe[k]!=None else None] for k in range(start,len(dates),5)])

def dump(path,v):
    def fmt(x):
        if isinstance(x,float):
            return round(x,6)
        if isinstance(x,dict):
            return {k:fmt(n) for k,n in x.items()}
        if isinstance(x,(list,tuple)):
            return [fmt(n) for n in x]
        return x
    path.write_text(json.dumps(fmt(v),ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n")

def generate(db):
    d=db["cal"][-1]
    first=str(int(d[:4])-5)+d[4:]
    now=dt.datetime.now(CN).isoformat(timespec="seconds")
    history=ROOT/"radar-days.json"
    ledger=json.loads(history.read_text()) if history.exists() else {}
    sectors=[]
    for code in list(UNIVERSE)[1:]:
        s=sector(db,code,first,ledger)
        print(code,s.get("error") or s.get("unavailable") or [s["start"],s["sessions"],s["tests"]["P0.1"]["total"],s["tests"]["P0.1"]["entries"],s["weightDates"],s["valuationDays"],s["earnings"]["count"]],flush=True)
        sectors.append(s)
    valid=[s for s in sectors if "price" in s]
    if not valid or not all("tests" in s for s in sectors[:3]):
        raise RuntimeError("Core series invalid, withholding publication")
    if ledger and max(ledger)>d:
        raise RuntimeError("Refuse rollback")
    observation=dict(version=VERSION,observed=now,rows={s["code"]:{k:s[k] for k in
        ("models","risk","value","timing","breadth","earnings","dimensions")} for s in valid})
    if d not in ledger or ledger[d].get("version")!=VERSION:
        ledger[d]=observation
    from radar.review import review,markdown,frac
    from radar import lab,factor_lab,rolling
    report=review(sectors,ledger,db)
    report["sellAudit"]=combine(valid,db["cal"])
    report["sellChecks"]=annual(valid)
    report["profitWindows"]=profit_aggregate(valid)
    report["sellForward"]=observe(db,valid,ledger,now)
    report["sellSectors"]={}
    for s in valid:
        x=s["exits"]
        x["width"]=report["diagnostics"].get(s["code"],{}).pop("width",[])
        report["sellSectors"][s["code"]]=dict(name=s["name"],full=s["full"],high=x["high"],
            start=x["start"],peaks=len(x["peaks"]),available=x["available"],
            rules={k:dict(**r["summary"],hits=r["hits"],eligible=r["peaks"]) for k,r in x["rules"].items()})
    report["experiments"]["E008"].update(samples=report["sellAudit"]["E008"]["n"],status="历史探索，未晋级")
    research=lab.evaluate(db,valid,ledger,now,first)
    report["entryLab"]=lab.brief(research)
    factors=factor_lab.evaluate(db,research,ledger,now)
    report["factorLab"]=factor_lab.brief(factors)
    for k,info in factors["tests"].items():
        if k not in ("E002","E003"):
            report["experiments"][k].update(samples=info["yes"]["n"],
                status="入场样本对照，未晋级" if info["contrast"] else "缺少可比分组")
    roll=rolling.scan(db,first)
    rolling.prospective(db,roll,ledger,now)
    report["revisionScan"]=rolling.brief(roll)
    dump(ROOT/"study-revisions.json",roll)
    dump(ROOT/"study-factors.json",factors)
    for key,n in (("E009",research["E009"]["20"]["wave"]["n"]),("E010",research["E010"]["summary"]["n"])):
        report["experiments"][key].update(samples=n,status="历史波次，前瞻观察中")
    dump(ROOT/"study-lab.json",research)
    dump(ROOT/"radar-review.json",report)
    (ROOT/"latest.md").write_text(markdown(sectors,d,report)+lab.markdown(research,frac)+factor_lab.markdown(factors,frac)+rolling.markdown(roll,frac))
    dump(history,ledger)
    for s in valid:
        dump(ROOT/("study-exits-"+s["code"]+".json"),dict(asof=d,code=s["code"],**s.pop("exits")))
        if "tests" not in s:
            continue
        dump(ROOT/("study-"+s["code"]+".json"),{k:s.pop(k) for k in ("tests","audit","folds","sensitivity","events","anchors","percentiles","historyTest")})
    dump(OUT,dict(schema=1,asof=d,generated=now,source="Tushare relay",version=VERSION,benchmark=BENCH,
                  commit=os.getenv("GITHUB_SHA"),weights=WEIGHTS,experiments=EXPERIMENTS,
                  marketDays=len(db.get("market",{})),sampleDays=len(set(db.get("sample",{}))-set(db.get("market",{}))),forecastThrough=db.get("through"),sectors=sectors,
                  breadthDate=latest_breadth()))
    print("Published aggregates",len(valid),d)

def latest_breadth():
    path=ROOT/"history.json"
    return max((r["trade_date"] for r in json.loads(path.read_text())["records"]),default=None) if path.exists() else None

if __name__=="__main__":
    db=open_cache()
    if os.getenv("OFFLINE")=="true":
        os.environ.pop("TUSHARE_TOKEN",None)
        published=json.loads(OUT.read_text())
        if not db.get("cal") or db["cal"][-1]!=published["asof"] or len(db.get("market",{}))<published["marketDays"]:
            raise RuntimeError("No matching current snapshot")
        print("Recompute using the last validated snapshot",published["asof"])
        generate(db)
        raise SystemExit(0)
    now=dt.datetime.now(CN)
    bound=(now.date()-dt.timedelta(days=int(now.hour<17))).strftime("%Y%m%d")
    if not db.get("cal") or db["cal"][-1]!=bound or os.getenv("GITHUB_EVENT_NAME")!="push":
        refresh(db)
    if not db["prices"].get("931688.CSI"):
        _,gaps,breaks=daily(db,"931688.CSI",db["cal"])
        db["issues"]["931688.CSI"]=dict(gaps=gaps,breaks=breaks)
    if os.getenv("GITHUB_EVENT_NAME")!="push" or not db.get("market"):
        fill(db,20)
    elif len(db["market"])<86:
        fill(db,20,fetch_reports=False)
    if not db.get("rates") or not db.get("plans") or os.getenv("GITHUB_EVENT_NAME")!="push":
        from scripts.history_pack import context
        context(db)
    from radar.extra import matched_multiples
    extended(db,3 if os.getenv("GITHUB_EVENT_NAME")=="push" else 28)
    matched_multiples(db)
    from radar.rolling import archive_live
    archive_live(db)
    generate(db)
    save_cache(db)
