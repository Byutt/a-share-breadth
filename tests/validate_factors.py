"""Release gate for exported aggregates. No secret or market cache required."""
import json
from pathlib import Path
from statistics import mean

def validate(root):
    def read(file):
        return json.loads((root/(file+".json")).read_text())
    def close(a,b):
        if a is None or b is None:
            assert a==b,(a,b)
        else:
            assert abs(a-b)<.000003,(a,b)
    def inspect(x):
        if isinstance(x,list):
            for part in x:
                inspect(part)
        if isinstance(x,dict):
            assert not set(x).intersection({"token","ts_code","np","org_name","caps","prices","reports","w","ttm","create_time","index_weight","daily_basic"})
            for part in x.values():
                inspect(part)
    f=read("study-factors")
    inspect(f)
    feed,review,lab=read("radar"),read("radar-review"),read("study-lab")
    assert feed["asof"]==review["asof"]==lab["asof"]==f["asof"]==review["factorLab"]["asof"]
    assert f["version"]==review["factorLab"]["version"] and f["promote"] is False
    def key(e):
        return e["code"],e["signal"]
    old={key(e):e for e in lab["entries"]}
    assert len(old)==len(f["entries"])==len(set(map(key,f["entries"])))
    for e in f["entries"]:
        prior=old[key(e)]
        for h,base in prior["windows"].items():
            r=e["outcomes"][h]
            close(r["net"],base["original"])
            close(r["excess"],base["relative"])
            assert -1<=r["drawdown"]<=0 and r["exit"]>e["signal"]
    for r in f["entries"]+f["anchors"]+list(f["current"].values())+f["forward"]["entries"]:
        assert r["weightAsOf"] is None or r["weightAsOf"]<r["signal"]
        if r["revision"] is not None:
            assert r["forecastReady"] and r["pairs"]>=10 and r["matchedWeight"]>=.70
        if r["stress"] is not None:
            assert r["forecastReady"] and r["peWeight"]>=.80
            close(r["stress"]*.8,r["forward"])
        else:
            assert r["forward"] is None and r["trailing"] is None
        if r["revision"] is None:
            assert r["flags"]["E001"] is None and r["flags"]["E004"] is None
        if r["stress"] is None:
            assert r["flags"]["E005"] is None
    for pack in [f,f["forward"]]:
        for k,x in pack["tests"].items():
            h=str(x["h"])
            complete=[e for e in pack["entries"] if h in e["outcomes"]]
            eligible=[e for e in complete if e["flags"][k] is not None]
            assert x["total"]==len(pack["entries"])==x["pending"]+x["missing"]+x["comparable"]
            assert len(eligible)==x["comparable"]==x["yes"]["n"]+x["no"]["n"]
            assert x["pending"]==len(pack["entries"])-len(complete)
            assert x["missing"]==len(complete)-len(eligible)
            assert x["yes"]["n"]==sum(e["flags"][k] for e in eligible)
            if eligible:
                close(x["original"],mean(e["outcomes"][h]["net"] for e in eligible))
                close(x["screened"],mean(e["outcomes"][h]["net"] if e["flags"][k]==(k not in ("E001","E003")) else 0 for e in eligible))
            else:
                assert x["original"] is None and x["screened"] is None
    scan=read("study-revisions")
    inspect(scan)
    assert scan["asof"]==f["asof"] and scan["version"]==f["version"]
    assert scan["days"]==sorted(set(scan["days"]))
    assert len(scan["days"])==scan["sessions"]==sum(s["n"] for s in scan["spans"])
    lookup={k:dict(v) for k,v in scan["series"].items()}
    for r in f["entries"]+f["anchors"]:
        if r["signal"]<"20261216":
            close(r["revision"],lookup.get(r["code"],{}).get(r["signal"]))
    for k,x in scan["tests"].items():
        assert len(x["events"])==x["n"]+x["pending"]
        assert x["waves"]<=x["n"] and x["matched"]<=x["n"]
        for e in x["events"]:
            close(e["revision"],lookup[e["code"]][e["signal"]])
            if e["result"]:
                assert e["signal"]<e["result"]["exit"]<=scan["asof"]
    print("Verified rolling revisions",scan["sessions"])
    print("Verified factor inputs, cutoffs and paired net returns",f["asof"],len(old),len(f["anchors"]))

if __name__=="__main__":
    validate(Path("data"))
