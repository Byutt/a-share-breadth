"""Build a separate encrypted forecast archive for already identified research dates."""
import json
from pathlib import Path
from radar.source import day,open_cache,save_cache
from radar.panel import reports
from radar.extra import daily_snapshot,save_multiples

def requested():
    data=json.loads(Path("data/study-lab.json").read_text())
    return sorted({r["signal"] for r in data["entries"]}|{"20240924","20250407"})

def dates_for(d):
    return [day(d,j) for j in range(-210,0)]

def spans(dates):
    groups=[]
    for t in sorted(dates):
        if not groups or day(groups[-1][-1],1)!=t or len(groups[-1])>=28:
            groups.append([])
        groups[-1].append(t)
    return groups

def capture(archive,days):
    tmp={"reports":{}}
    try:
        reports(tmp,days[0],days[-1])
    except ValueError as exc:
        if len(days)==1 or str(exc) not in ("pagination repeated","forecast page limit"):
            raise
        mid=len(days)//2
        capture(archive,days[:mid])
        capture(archive,days[mid:])
        return
    for t in days:
        archive["reports"][t]=tmp["reports"].get(t,[])

def warm(db,targets):
    archive=db.setdefault("forecastArchive",{"reports":{},"caps":{}})
    loaded=archive["reports"]
    needed=set().union(*(dates_for(t) for t in targets))
    # Join adjacent windows, including the post-Lunar-New-Year gap in 2024.
    # Never infer a missing date from a later record.
    needed.update(day("20240219",k) for k in range(8))
    # Copy only fully requested days of the live report history.
    if db.get("through") and db.get("reports"):
        for t in sorted(needed):
            if max(min(db["reports"]),day(db["cal"][-1],-210))<=t<=db["through"]:
                loaded.setdefault(t,db["reports"].get(t,[]))
    todo=spans(needed-set(loaded))
    print("Archive requests",len(targets),len(needed),len(todo),flush=True)
    for k,window in enumerate(reversed(todo)):
        capture(archive,window)
        if k%7==6:
            save_cache(db)
            print("Archive progress",k+1,len(todo),flush=True)
    save_cache(db)
    for d in targets:
        rows=[row for t in dates_for(d) for row in loaded[t]]
        print("Archive coverage",d,len(rows),sum(r[4]<d for r in rows),flush=True)
        if d not in archive["caps"] or d not in archive.get("ttm",{}):
            raw=daily_snapshot(db,d)
            save_multiples(archive,d,raw)
    save_cache(db)
    print("Archive complete",len(targets),len(needed),sum(len(loaded[d]) for d in needed))

if __name__=="__main__":
    db=open_cache()
    if not db.get("cal") or not db.get("weights"):
        raise RuntimeError("Snapshot unavailable")
    warm(db,requested())
