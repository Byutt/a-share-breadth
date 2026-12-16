"""Offline, aggregate-only regression audit on the last successful encrypted snapshot."""
import json
import os
import tempfile
from pathlib import Path
from radar import publish
from radar.source import open_cache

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
        print("Audit checks",json.dumps(report["sellChecks"]))
        for method,r in report["sellAudit"].items():
            if not 0<=r["wins"]<=r["n"] or r["hits"]>r["eligible"]:
                raise AssertionError("bad aggregate")
            print("Audit method",method,json.dumps({k:v for k,v in r.items() if k!="horizons"}))
        for code in report["sellSectors"]:
            x=json.loads((Path(tmp)/("study-exits-"+code+".json")).read_text())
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
