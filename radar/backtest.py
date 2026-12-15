"""Close signals, next open execution. No synthetic fills for missing price dates."""
from statistics import mean,stdev
from math import sqrt
from bisect import bisect_left
from radar.source import day

COST=.001
HORIZONS=(5,20,60,120,240)
def dd(x):
    return x[-1]/max(x)-1

def dip(c,b,i,threshold=.2):
    return i>=60 and dd(c[i-59:i+1])<=-threshold and c[i]>mean(c[i-19:i+1]) and c[i-1]<=mean(c[i-20:i]) and c[i]/c[i-5]>b[i]/b[i-5]

def rank(dates,hist,i,years,key):
    # Prior observations only. Require a full span and >=95% positive, non-missing multiples.
    d=dates[i]
    a=str(int(d[:4])-years)+("0228" if d[4:]=="0229" else d[4:])
    if dates[0]>day(a,10) or not hist.get(d) or not hist[d][key]:
        return
    window=dates[bisect_left(dates,a):i]
    values=[hist[t][key] for t in window if hist.get(t) and hist[t][key]]
    if len(values)<.95*len(window) or len(values)<years*220:
        return
    v=hist[d][key]
    return sum((x<v)+.5*(x==v) for x in values)/len(values)

def snapshot(c,b,i):
    changes=[c[j]-c[j-1] for j in range(i-13,i+1)]
    denom=sum(map(abs,changes))
    return dict(dd20=dd(c[i-19:i+1]),dd60=dd(c[i-59:i+1]),
                dd250=dd(c[i-249:i+1]) if i>=249 else None,
                rsi=100*sum(max(x,0) for x in changes)/denom if denom else 50.,
                above20=c[i]>mean(c[i-19:i+1]),
                cross=c[i]>mean(c[i-19:i+1]) and c[i-1]<=mean(c[i-20:i]),
                relative20=(c[i]/c[i-20])/(b[i]/b[i-20])-1,
                volatility=stdev(c[j]/c[j-1]-1 for j in range(i-19,i+1))*sqrt(252),
                signal=dip(c,b,i),regime="强" if i>=199 and b[i]>mean(b[i-199:i+1]) else ("弱" if i>=199 else None))

def metrics(nav):
    peak=1
    draw=0
    for x in nav:
        peak=max(x,peak)
        draw=min(draw,x/peak-1)
    r=[b/a-1 for a,b in zip([1.]+nav,nav)]
    vol=stdev(r) if len(r)>1 else 0
    downside=sqrt(mean(min(v,0)**2 for v in r))
    cagr=nav[-1]**(252/len(nav))-1
    return dict(total=nav[-1]-1,cagr=cagr,drawdown=draw,
                sharpe=mean(r)*sqrt(252)/vol if vol else None,
                sortino=mean(r)*sqrt(252)/downside if downside else None,
                calmar=cagr/-draw if draw else None)

def simulate(d,o,c,b,start,kind,pe=None,targets=None,cost=COST,threshold=.2,hold=120,stop=None):
    end=len(d) if stop is None else stop
    nav,signals,trades=[],[],[]
    units=turn=0.
    cash=1.
    entry=None
    for i in range(start,end):
        v=cash+units*o[i]
        target=None
        if kind=="hold":
            target=1 if i==start else None
        elif kind=="dca":
            if i==start or d[i][:6]!=d[i-1][:6]:
                target=(units*o[i]+min(cash,1/60))/v if cash>1e-9 else None
        elif kind=="P0.1":
            if entry is not None and i-entry>=hold:
                target=0
            elif entry is None and dip(c,b,i-1,threshold):
                target=1
        elif kind=="MA60":
            target=float(c[i-1]>mean(c[i-60:i]))
        elif kind=="PE":
            x=pe[i-1]
            if x is None:
                return None
            if x<=.2:
                target=1
            elif x>=.5:
                target=0
        elif kind in ("V1","V2"):
            if targets is None or targets[i-1] is None:
                return None
            if entry is not None and i-entry>=240:
                target=0
            elif i==start or targets[i-1]!=targets[i-2] or (entry is None and targets[i-1]>0):
                target=targets[i-1]
        else:
            raise ValueError(kind)
        if target is not None:
            change=target*v-units*o[i]
            if abs(change)>1e-9:
                turn+=abs(change)/v
                if entry is None and target>0:
                    entry=i
                    before=v
                    signals.append(dict(signal=d[i-1] if kind not in ("hold","dca") else None,entry=d[i]))
                if change>0:
                    cash=max(0,cash-change)
                    units+=change*(1-cost)/o[i]
                else:
                    cash+=(-change)*(1-cost)
                    units=target*v/o[i]
                if target==0 and entry is not None:
                    trades.append(cash/before-1)
                    signals[-1].update(exit=d[i],net=trades[-1])
                    entry=None
        nav.append(cash+units*c[i])
    wins=[x for x in trades if x>0]
    losses=[x for x in trades if x<0]
    result=metrics(nav)
    result.update(entries=len(signals),closed=len(trades),win=len(wins)/len(trades) if trades else None,
                  payoff=-mean(wins)/mean(losses) if wins and losses else None,
                  turnover=turn,position=units*c[end-1]/nav[-1],signals=signals,
                  curve=[[d[j+start],round(n,5)] for j,n in enumerate(nav) if j%5==0 or j==len(nav)-1])
    return result

def outcomes(d,o,c,b,i,bo):
    row={"date":d[i],"signal":dip(c,b,i),"windows":{}}
    if i>=60:
        row["filters"]=dict(deep=dd(c[i-59:i+1])<=-.20,
          cross=c[i]>mean(c[i-19:i+1]) and c[i-1]<=mean(c[i-20:i]),
          strong=c[i]/c[i-5]>b[i]/b[i-5])
    if i+1>=len(d):
        return row
    for h in HORIZONS:
        if i+h>=len(d):
            break
        initial=o[i+1]
        stats=metrics([v/initial for v in c[i+1:i+h+1]])
        row["windows"][str(h)]=dict(net=stats["total"],drawdown=stats["drawdown"],
                                    excess=stats["total"]-(b[i+h]/bo[i+1]-1))
    return row

def validation(d,o,c,b,start):
    # No fitting. Walk-forward windows do not share outcome labels with the training block.
    folds=[]
    for i in range(start+504+120+20,len(d)-119,252):
        stop=min(len(d),i+252)
        test=simulate(d,o,c,b,i,"P0.1",stop=stop)
        folds.append(dict(trainEnd=d[i-141],begin=d[i],end=d[stop-1],entries=test["entries"],net=test["total"]))
    return folds

def forward(d,o,c,b,code,ledger,version,model):
    """Only complete six-dimension observations captured before the next open."""
    targets=[]
    for j,t in enumerate(d[:-1]):
        entry=ledger.get(t,{})
        mdl=entry.get("rows",{}).get(code,{}).get("models",{}).get(model,{})
        observed=entry.get("observed","")
        cutoff=d[j+1][:4]+"-"+d[j+1][4:6]+"-"+d[j+1][6:]+"T09:30:00+08:00"
        usable=entry.get("version")==version and mdl.get("coverage")==100 and observed and observed<cutoff
        targets.append(mdl.get("position") if usable else None)
    start=max((j+2 for j,v in enumerate(targets) if v is None),default=1)
    if len(d)-start<60:
        return None
    result=simulate(d,o,c,b,start,model,targets=targets)
    result["start"]=d[start]
    return result

def split_diagnostics(d,o,c,b,start):
    """Fixed P0.1 and one-filter omissions. Exploratory results only."""
    n=len(d)-start
    parts={}
    for key,left,right in (("development",0,.5),("validation",.5,.75),("historicalHoldout",.75,1)):
        a=start+int(n*left)+(20 if left else 0)
        z=start+int(n*right)-(120 if right<1 else 0)
        if z-a<120:
            continue
        r=simulate(d,o,c,b,a,"P0.1",stop=z)
        parts[key]=dict(begin=d[a],end=d[z-1],entries=r["entries"],net=r["total"],dd=r["drawdown"])
    groups={}
    for remove in ("none","deep","cross","strong"):
        last=-120
        samples=[]
        for j in range(max(60,start),len(d)-120):
            if j-last<120:
                continue
            if remove!="deep" and dd(c[j-59:j+1])>-.2:
                continue
            if remove!="cross" and not (c[j]>mean(c[j-19:j+1]) and c[j-1]<=mean(c[j-20:j])):
                continue
            if remove!="strong" and c[j]/c[j-5]<=b[j]/b[j-5]:
                continue
            last=j
            samples.append(c[j+120]/o[j+1]-1)
        groups[remove]=dict(count=len(samples),mean120=mean(samples) if samples else None)
    return dict(splits=parts,ablation=groups)
