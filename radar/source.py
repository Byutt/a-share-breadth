"""Only authenticated ciphertext crosses runs. Historical revisions are refreshed on overlap."""
import datetime as dt
import hashlib, hmac, json, os, zlib, re
from collections import defaultdict
from math import isfinite
from pathlib import Path
from zoneinfo import ZoneInfo
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from scripts.relay import api_call, token

UNIVERSE = {
    "000300.SH": ("沪深300","20050408"),
    "000688.SH": ("科创50","20200723"),
    "000698.SH": ("科创100","20230807"),
    "399006.SZ": ("创业板指","20100601"),
    "H30184.CSI": ("半导体","20130715"),
    "931688.CSI": ("AI算力","20220721"),
    "931494.CSI": ("消费电子","20200612"),
    "H30590.CSI": ("机器人","20150210"),
    "930651.CSI": ("计算机及AI应用","20150605"),
    "931160.CSI": ("通信","20130715")
}
BENCH = "000300.SH"
CN = ZoneInfo("Asia/Shanghai")
DATE = "%Y%m%d"
CACHE = Path(".private/market.bin")
AAD = b"breadth-lab/radar/market/v1"
def open_cache():
    if not CACHE.exists():
        return {}
    raw=CACHE.read_bytes()
    try:
        return json.loads(zlib.decompress(cipher().decrypt(raw[:12], raw[12:], AAD)))
    except Exception:
        print("Cache unavailable or key rotated. Rebuilding.")
        return {}

def cipher():
    return AESGCM(hmac.digest(token().encode(),AAD,"sha256"))

def save_cache(db):
    CACHE.parent.mkdir(exist_ok=True)
    nonce = os.urandom(12)
    raw = zlib.compress(json.dumps(db,allow_nan=False,separators=(",",":")).encode())
    CACHE.write_bytes(nonce+cipher().encrypt(nonce,raw,AAD))

def day(s,n=0):
    return (dt.datetime.strptime(s,DATE)+dt.timedelta(days=n)).strftime(DATE)

def query(name,params,fields):
    return api_call(name,params,fields,delay=2.1)

def calendar(end):
    cal={}
    for a,b in [("20150101","20201231"),("20210101",end)]:
        rows=query("trade_cal",dict(exchange="SSE",start_date=a,end_date=b),"cal_date,is_open")
        for r in rows:
            d=str(r["cal_date"])
            if not a<=d<=b or d in cal or str(r["is_open"]) not in ("1","0"):
                raise ValueError("invalid calendar")
            cal[d]=int(r["is_open"])
        if sum(a<=d<=b for d in cal)!=(dt.datetime.strptime(b,DATE)-dt.datetime.strptime(a,DATE)).days+1:
            raise ValueError("truncated trade_cal")
    dates=sorted(d for d in cal if cal[d])
    if any(dt.datetime.strptime(d,DATE).weekday()>4 for d in dates):
        raise ValueError("weekend session")
    return dates

def valid(row,code,dates):
    if row["ts_code"]!=code or str(row["trade_date"]) not in dates:
        return False
    try:
        o,h,l,c,p=[float(row[k]) for k in ("open","high","low","close","pre_close")]
        return all(isfinite(v) and v>0 for v in (o,h,l,c,p)) and l<=min(o,c)<=max(o,c)<=h and abs(c/p-1)<.31
    except (TypeError,ValueError):
        return False

def positive(x):
    try:
        n=float(x)
        return n if isfinite(n) and n>0 else None
    except (ValueError,TypeError):
        return None

def daily(db,code,cal):
    expected=[d for d in cal if d>=UNIVERSE[code][1]]
    sessions=set(expected)
    history=db.setdefault("prices",{}).setdefault(code,{})
    fields="ts_code,trade_date,open,high,low,close,pre_close"
    close_only=code=="931688.CSI"
    def fetch(a,b):
        rows=query("index_daily",dict(ts_code=code,start_date=a,end_date=b),fields)
        seen=set()
        for r in rows:
            d=str(r["trade_date"])
            if d in seen or not a<=d<=b or r["ts_code"]!=code:
                raise ValueError("index key mismatch")
            seen.add(d)
            if (close_only and d in sessions and positive(r["close"]) and positive(r["pre_close"])
                and abs(float(r["close"])/float(r["pre_close"])-1)<.31):
                history[d]=[None,float(r["close"]),float(r["pre_close"])]
            elif valid(r,code,sessions):
                history[d]=[float(r[k]) for k in ("open","close","pre_close")]
            else:
                history.pop(d,None)
        return len(rows)
    start=sorted(history)[-5] if len(history)>5 else expected[0]
    for d in list(history):
        if d>=start:
            del history[d]
    size=fetch(start,expected[-1])
    missing=[d for d in expected if d not in history]
    if size and missing and not db.get("checked",{}).get(code)==cal[-1][:6]:
        db.setdefault("checked",{})[code]=cal[-1][:6]
        months=sorted({d[:6] for d in missing},reverse=True)
        for month in months[:3]:
            batch=[d for d in expected if d.startswith(month)]
            fetch(batch[0],batch[-1])
    gaps=[d for d in expected if d not in history]
    breaks=[b for a,b in zip(expected,expected[1:]) if a in history and b in history and abs(history[a][1]/history[b][2]-1)>.0005]
    print(code,"received",size,"calendar",len(expected),"gaps",len(gaps),gaps[-4:],"breaks",len(breaks),breaks[-4:],flush=True)
    return history, gaps, breaks

def valuation(db,code,end):
    hist=db.setdefault("basic",{}).setdefault(code,{})
    a=day(max(hist),-10) if hist else max(UNIVERSE[code][1],"20150101")
    rows=query("index_dailybasic",dict(ts_code=code,start_date=a,end_date=end),"ts_code,trade_date,pe,pe_ttm,pb,turnover_rate")
    seen=set()
    for r in rows:
        d=str(r["trade_date"])
        if d in seen or r["ts_code"]!=code or not a<=d<=end:
            raise ValueError("basic key")
        seen.add(d)
        hist[d]=[positive(r[k]) for k in ("pe","pe_ttm","pb","turnover_rate")]
    return hist

def weights(db,code,end):
    hist=db.setdefault("weights",{}).setdefault(code,{})
    a=day(max(hist),-5) if hist else max(UNIVERSE[code][1],"20150101")
    def collect(a,b):
        rows=query("index_weight",dict(index_code=code,start_date=a,end_date=b),"index_code,con_code,trade_date,weight")
        if len(rows)>=4000 and a!=b:
            mid=day(a,(dt.datetime.strptime(b,DATE)-dt.datetime.strptime(a,DATE)).days//2)
            collect(a,mid)
            collect(day(mid,1),b)
            return
        by_date=defaultdict(dict)
        for r in rows:
            d,s,w=str(r["trade_date"]),r["con_code"],positive(r["weight"])
            if not (a<=d<=b and r["index_code"]==code and re.fullmatch(r'\d{6}\.(SH|SZ|BJ)',s) and w and s not in by_date[d]):
                raise ValueError("weights key")
            by_date[d][s]=w
        for d,positions in by_date.items():
            if abs(sum(positions.values())-100)<.25:
                hist[d]=positions
    collect(a,end)
    return hist

def refresh(db):
    now=dt.datetime.now(CN)
    end=(now.date()-dt.timedelta(days=int(now.hour<17))).strftime(DATE)
    cal=calendar(end)
    print("calendar",cal[0],cal[-1],len(cal),flush=True)
    db["cal"]=cal
    db["issues"]={}
    for code in UNIVERSE:
        try:
            p,gaps,breaks=daily(db,code,cal)
            db["issues"][code]=dict(gaps=gaps,breaks=breaks)
        except Exception as e:
            print(code,"price",type(e).__name__,flush=True)
            if code==BENCH:
                raise
            continue
        for fn in (valuation,weights):
            if code==BENCH and fn==weights:
                continue
            try:
                x=fn(db,code,cal[-1])
                print(code,fn.__name__,len(x),min(x,default=None),max(x,default=None),flush=True)
            except Exception as e:
                print(code,fn.__name__,type(e).__name__,flush=True)
    if cal[-1] not in db["prices"][BENCH]:
        raise RuntimeError("stale benchmark")
    save_cache(db)

if __name__=="__main__":
    refresh(open_cache())
