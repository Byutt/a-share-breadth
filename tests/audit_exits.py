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

def run():
    db=open_cache()
    if not db.get('prices'):
        raise RuntimeError("No usable snapshot")
    os.environ.pop("TUSHARE_TOKEN",None)
    with tempfile.TemporaryDirectory() as tmp:
        publish.ROOT=Path(tmp)
        publish.OUT=Path(tmp)/"radar.json"
        publish.generate(db)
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
