"""Frozen 2026-12-16 research specifications. Inputs are signed fractions."""
from statistics import mean
from math import isfinite

VERSION="2026-12-16.r2"
WEIGHTS={"V1":(30,25,15,15,10,5),"V2":(25,25,15,20,10,5)}
DIMS=("valuation","earnings","panic","breadth","macro","catalyst")
EXPERIMENTS={
"E001":"90日盈利下修≥10%时否决，比较120日左尾",
"E002":"五日MA20宽度回升≥15个百分点，比较60日超额",
"E003":"等权落后指数≥1个百分点，比较20日回撤",
"E004":"股价下跌且预测上调，比较120日超额",
"E005":"按次年盈利不变及下调20%重算估值，比较240日回撤",
"E006":"政策后五日保留首日涨幅一半，比较60日超额",
"E007":"产业链相对强度前1/3，比较60日超额",
"E008":"60日回撤达8%且连续两日收于MA20以下，检验空仓60日的净优势",
"E009":"五日上涨且跑赢沪深300后再入场，对照原入场与无条件延迟",
"E010":"多个科技指数同步站回MA20，检验等资金组合60日超额"}
def clip(x):
    return min(100.,max(0.,x))

def grade(score):
    return next(g for floor,g in [(90,"S"),(80,"A"),(65,"B"),(50,"C"),(0,"D")] if score>=floor)

def score(version,dims,reversal=False,deteriorating=False,veto=False):
    inputs=[dims.get(k) for k in DIMS]
    if any(v is not None and (not isfinite(v) or not 0<=v<=100) for v in inputs):
        raise ValueError("invalid score")
    weights=WEIGHTS[version]
    coverage=sum(w for v,w in zip(inputs,weights) if v is not None)
    reasons=[]
    if None in inputs[:2]:
        reasons.append("缺估值或盈利")
    if coverage<80:
        reasons.append("有效权重低于80%")
    if veto:
        reasons.append("风险否决")
    result=dict(coverage=coverage,score=None,grade=None,position=None,reasons=reasons)
    if reasons:
        return result
    raw=sum(w*v for v,w in zip(inputs,weights) if v is not None)/coverage
    if deteriorating and raw>=80:
        reasons.append("盈利恶化，上限B")
        raw=79.99
    if not reversal and raw>=90:
        reasons.append("未确认反转，上限A")
        raw=89.99
    g=grade(raw)
    result.update(score=round(raw,4),grade=g,position={"S":.8,"A":.5,"B":.2}.get(g,0))
    return result

def factors(p,br,earn,macro=None,catalyst=None,veto=False):
    ranks=[p.get(k) for k in ("pe3","pb3")]
    rev=earn.get("revision")
    breadth=None
    if all(k in br for k in ("ma20","ma60","delta5","low60")):
        breadth=mean([100*br["ma20"],100*br["ma60"],clip(50+250*br["delta5"]),100*(1-br["low60"])])
    panic=mean([clip(-p["dd60"]*300),100-p["rsi"]])
    trend=mean([100*int(p["above20"]),clip(50+500*p["relative20"]),100*int(p["cross"])])
    timing=mean([panic,trend])
    dims=dict(valuation=100*(1-mean(ranks)) if None not in ranks else None,
              earnings=clip(50+500*rev) if rev is not None else None,
              panic=panic,breadth=breadth,macro=macro,catalyst=catalyst)
    risk=mean([clip(-p["dd60"]*250),clip(100*p["volatility"]/.6),clip(50-500*p["relative20"])])
    reversal=p["above20"] and p["relative20"]>0 and br.get("delta5",0)>=.15
    results={k:score(k,dims,reversal,rev is not None and rev<=-.10+1e-12,veto or risk>=90) for k in WEIGHTS}
    value=mean([dims["valuation"],dims["earnings"]]) if None not in (dims["valuation"],dims["earnings"]) else None
    return dict(dimensions=dims,value=value,timing=timing,risk=risk,reversal=reversal,models=results)
