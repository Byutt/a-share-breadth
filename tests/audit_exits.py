"""Offline, aggregate-only regression audit on the last successful encrypted snapshot."""
import json
import os
import tempfile
from pathlib import Path
from radar import publish
from radar.source import open_cache

def verify_exit_prices(db,code,x):
    """Reconcile each export independently against dated observations in the snapshot."""
    prices=db["prices"][code]
    dates=[d for d in db["cal"] if d>=x["start"]]
    # Check all year labels including partial first and current years.
    for row in x["years"]:
        observed=[d for d in dates if d[:4]==row["year"]]
        assert len(observed)==row["sessions"]
        assert max(observed,key=lambda d:prices[d][1])==row["date"]
    for p in x["peaks"]:
        i=dates.index(p["date"])
        path=[prices[d][1] for d in dates[i+1:i+61]]
        peak=prices[p["date"]][1]
        assert len(path)==60 and max(path[:20])<peak and min(path)<=peak*.85+1e-9
        assert abs(min(path)/peak-1-p["drop"])<1e-6
    for rule,series in x["rules"].items():
        count=wins=0
        for e in series["events"]:
            signal=e["signal"]
            if not e["exit"]:
                assert signal==dates[-1] and not e["windows"]
                continue
            i=dates.index(e["exit"])
            assert db["cal"][db["cal"].index(e["exit"])-1]==signal
            opening=prices[e["exit"]][0]
            if rule=="E008":
                prefix=[prices[t][1] for t in db["cal"] if t<=signal and t in prices]
                assert prefix[-1]<=.92*max(prefix[-60:])+1e-8
                assert prefix[-1]*20<sum(prefix[-20:]) and prefix[-2]*20<sum(prefix[-21:-1])
            if rule=="P0.1":
                assert i-dates.index(e["entry"])==120
            for h in (5,20,60,120,240):
                span=dates[i:i+h]
                w=e["windows"].get(str(h))
                if len(span)<h:
                    assert w is None
                    continue
                avoided=(opening*.999*.999-prices[span[-1]][1])/opening
                assert abs(avoided-w["edge"])<1e-6 and w["good"]==(avoided>0)
                if h==60:
                    count+=1
                    wins+=int(avoided>0)
        assert (count,wins)==(series["summary"]["n"],series["summary"]["wins"])
    for key,group in x.get("profit",{}).items():
        for trial in group:
            i=dates.index(trial["entry"])
            target={j for j,t in enumerate(dates[i+1:i+241],1)
                    if prices[t][0]*.999**2>prices[trial["entry"]][0]}
            covered=set()
            for a,b,f,l in trial["ranges"]:
                assert dates[i+a]==f and dates[i+b]==l
                covered.update(range(a,b+1))
            assert target==covered and len(target)==trial["positive"]
            if key in ("P0.1","anchors"):
                print("Profit",key,code,trial["signal"],trial["entry"],trial["observed"],min(target,default=None),max(target,default=None),len(target),trial["best"],[(a,b) for a,b,_,_ in trial["ranges"]])
    print("Verified dates and net returns",code,len(dates),len(x["peaks"]))

def verify_factor_source(db,root):
    from statistics import mean
    from math import prod
    from radar.source import day
    from validate_factors import validate
    validate(root)
    data=json.loads((root/"study-factors.json").read_text())
    daily={**db.get("sample",{}),**db.get("market",{})}
    dates=db["cal"]
    counts=[0,0]
    for record in data["entries"]:
        code=record["code"]
        px=db["prices"][code]
        i=dates.index(record["signal"])
        widths=[]
        for j in (i-5,i):
            t=dates[j]
            history=db["weights"].get(code,{})
            vintage=max((d for d in history if day(t,-50)<=d<t),default=None)
            if vintage is None or t not in daily:
                continue
            names=set(history[vintage])
            active=names&daily[t].keys()
            if len(active)<.85*len(names):
                continue
            if j==i:
                equal=mean(daily[t][name][0] for name in active)
                spread=equal+1-px[t][1]/px[dates[j-1]][1]
                assert abs(spread-record["spread"])<1e-6
                counts[1]+=1
            span=dates[j-19:j+1]
            common=set.intersection(names,*(set(daily.get(d,{})) for d in span))
            if len(common)<.8*len(names):
                continue
            above=[]
            for s in common:
                changes=[1+daily[d][s][0] for d in span]
                # Express each past value as a fraction of today's close.
                above.append(mean(1/prod(changes[z:]) for z in range(1,21))<1)
            widths.append(mean(above))
        if len(widths)==2:
            assert abs(widths[1]-widths[0]-record["delta"])<1e-6
            counts[0]+=1
    print("Verified reverse-normalized breadth and equal weights",*counts)
    for k in ("E002","E003"):
        print("Matched",k,json.dumps(data["tests"][k],ensure_ascii=False))

def run():
    db=open_cache()
    if not db.get('prices'):
        raise RuntimeError("No usable snapshot")
    os.environ.pop("TUSHARE_TOKEN",None)
    with tempfile.TemporaryDirectory() as tmp:
        publish.ROOT=Path(tmp)
        publish.OUT=Path(tmp)/"radar.json"
        publish.generate(db)
        verify_factor_source(db,Path(tmp))
        report=json.loads((Path(tmp)/"radar-review.json").read_text())
        print("Profit stats",json.dumps(report["profitWindows"].get("P0.1")))
        print("Audit checks",json.dumps(report["sellChecks"]))
        for method,r in report["sellAudit"].items():
            if not 0<=r["wins"]<=r["n"] or r["hits"]>r["eligible"]:
                raise AssertionError("bad aggregate")
            print("Audit method",method,json.dumps({k:v for k,v in r.items() if k!="horizons"}))
        for code in report["sellSectors"]:
            x=json.loads((Path(tmp)/("study-exits-"+code+".json")).read_text())
            verify_exit_prices(db,code,x)
            print("Audit peaks",code,x["high"],[(p["date"],p["drop"],list(p["hits"])) for p in x["peaks"]])
            if not x["available"]:
                continue
            for e in x["rules"]["P0.1"]["events"]:
                print("Audit sale",code,e["exit"],e["trade"],e["windows"].get("60"))
            print("Audit early",code,[(e["actual"],e["delta"]) for e in x["paired"] if e["early"]])
            print("Audit overlay",code,x["overlay"]["total"],x["hold"]["total"],x["overlay"]["drawdown"],x["hold"]["drawdown"])
            if any(e["exit"] and e["exit"]<=e["signal"] for r in x["rules"].values() for e in r["events"]):
                raise AssertionError("same-day execution")
if __name__=="__main__":
    run()
