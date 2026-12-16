"""Forward-only governance and a readable fallback when Pages is unavailable."""
from statistics import mean

from radar.models import EXPERIMENTS, VERSION
from radar.backtest import outcomes

def frac(x):
    return "—" if x is None else f"{x:.2%}"

def review(rows,ledger,db):
    d=db["cal"][-1]
    # One immutable observation per session and model spec in the Git history.
    report={"asof":d,"rule":VERSION,"champion":"V1","challenger":"V2","promote":False,
            "decision":"独立测试样本不足，禁止自动晋级","experiments":{},"diagnostics":{}}
    for eid,desc in EXPERIMENTS.items():
        report["experiments"][eid]=dict(description=desc,status="等待完整输入",samples=0)
    for row in rows:
        if "tests" not in row:
            continue
        code=row["code"]
        realized=[e["windows"]["120"] for e in row["events"] if "120" in e["windows"]]
        marks=row["anchors"]
        missed=[e["date"] for e in marks if not e["signal"] and e["windows"].get("120",{}).get("excess",0)>.1]
        days=[t for t in sorted(ledger) if code in ledger[t]["rows"] and ledger[t]["version"]==VERSION]
        def drift():
            if len(days)<80:
                return None
            x=[ledger[t]["rows"][code]["timing"] for t in days[-80:]]
            return mean(x[-20:])-mean(x[:-20])
        report["diagnostics"][code]=dict(missedAnchors=missed,mature120=len(realized),
              negative120=sum(e["net"]<0 for e in realized),timingDrift=drift(),
              firstSeen=days[0],dailyObservations=len(days))
        if not (db.get("market") or db.get("sample")):
            continue
        from radar.panel import breadth,constituents
        cal=db["cal"]
        px=db["prices"][code]
        bm=db["prices"]["000300.SH"]
        # Experimental historical breadth uses only the most recent prior monthly snapshot.
        diag=report["diagnostics"][code]
        diag["width"]=[]
        diag["anchors"]={}
        def width(t):
            return breadth(db,t,constituents(db,code,t)[1])
        for event in marks:
            i=cal.index(event["date"])
            diag["anchors"][event["date"]]=[width(cal[i+k]).get("ma20") for k in (-5,0,5) if 0<=i+k<len(cal)]
        subset=cal[-260:]
        if any(t not in px or t not in bm for t in subset):
            continue
        o,c,b,bo=([x[t][idx] for t in subset] for x,idx in ((px,0),(px,1),(bm,1),(bm,0)))
        last={"E002":-60,"E003":-20}
        history={}
        for j,t in enumerate(subset):
            br=width(t)
            diag["width"].append([t,br.get("ma20"),br.get("ma60")])
            if j<1 or not br:
                continue
            if "ma20" in br:
                history[j]=br["ma20"]
            for eid,h,trigger in (
                ("E002",60,j in history and j-5 in history and history[j]-history[j-5]>=.15),
                ("E003",20,j>0 and "equal" in br and br["equal"]-(c[j]/c[j-1]-1)<=-.01)):
                if not trigger or j-last[eid]<h or j+h>=len(subset):
                    continue
                last[eid]=j
                result=outcomes(subset,o,c,b,j,bo)["windows"][str(h)]
                exp=report["experiments"][eid]
                exp.setdefault("events",[]).append(dict(code=code,date=t,**result))
                exp.update(status="探索样本，板块相关性未剔除",samples=exp["samples"]+1)
    for v in report["experiments"].values():
        if v["samples"]:
            v["meanExcess"]=mean(r["excess"] for r in v["events"])
    return report

def markdown(rows,d,report):
    lines=["# 科技买点雷达 · "+d,"","按固定顺序展示。空白指标以 — 标注。研究结果不构成交易建议。","",
           "|板块|有效权重 V1|V1 / V2|价值|择时|风险 ↑|PE三年分位|盈利修正|MA20宽度|P0.1|",
           "|---|---:|---|---:|---:|---:|---:|---:|---:|---|"]
    def n(v):
        return "—" if v is None else f"{v:.1f}"
    for s in rows:
        if "price" in s:
            lines.append("|"+"|".join([s["name"],str(s["models"]["V1"]["coverage"])+"%"," / ".join((s["models"][m]["grade"] or "—") for m in ("V1","V2")),n(s["value"]),n(s["timing"]),n(s["risk"]),frac(s["price"]["pe3"]),frac(s["earnings"]["revision"]),frac(s["breadth"].get("ma20")),"触发" if s["price"]["signal"] else "未触发"])+"|")
    lines.extend(["","## P0.1 历史模拟","","|板块|起点|累计|年化|最大回撤|夏普|平仓/入场|胜率|持有累计|MA60累计|","|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for s in rows:
        if "tests" not in s:
            lines.append("|"+s["name"]+"|"+(s.get("unavailable") or s.get("error","数据不足"))+"|"+"—|"*8)
            continue
        t=s["tests"]["P0.1"]
        lines.append("|"+"|".join([s["name"],s["start"],frac(t["total"]),frac(t["cagr"]),frac(t["drawdown"]),n(t["sharpe"]),str(t["closed"])+"/"+str(t["entries"]),frac(t["win"]),frac(s["tests"]["hold"]["total"]),frac(s["tests"]["MA60"]["total"])])+"|")
    lines.extend(["","从指数发布后连续可核实的行情预热 60 个交易日。次日开盘执行，单边成本 0.1%，仅计指数价格变化。胜率只看平仓，未平仓仍计入净值。","","## 指定事件复盘","","下表从事件下一交易日开盘算至第 120 日收盘，未扣交易成本。","","|板块|2024-09-24 触发 / 收益|2025-04-07 触发 / 收益|","|---|---|---|"])
    for s in rows:
        if "tests" in s:
            lines.append("|"+s["name"]+"|"+"|".join([("是" if a["signal"] else "否")+" / "+frac(a["windows"].get("120",{}).get("net")) for a in s["anchors"]])+"|")
    lines.extend(["","## P0.1 未通过的入场条件","","|板块|2024-09-24|2025-04-07|","|---|---|---|"])
    for s in rows:
        if "tests" in s:
            names={"deep":"回撤至少20%","cross":"当日上穿MA20","strong":"五日跑赢沪深300"}
            lines.append("|"+s["name"]+"|"+"|".join("、".join(names[k] for k,v in a.get("filters",{}).items() if not v) or "全部通过" for a in s["anchors"])+"|")
    lines.extend(["","## 卖点复核","","信号收盘确认，次日开盘退出，计入卖出与买回各 0.1% 成本。第 60 日收盘时，现金净值超过持有才记为有效。不同板块同期信号可能高度相关。","","|规则|有效/成熟|未成熟|平均优势|中位优势|接近高点/事后高点|按60日去重后有效/样本|","|---|---:|---:|---:|---:|---:|---:|"])
    for k,x in report["sellAudit"].items():
        lines.append(f'|{k}|{x["wins"]}/{x["n"]}|{x["pending"]}|{frac(x["meanEdge"])}|{frac(x["medianEdge"])}|{x["hits"]}/{x["eligible"]}|{x["clusterWins"]}/{x["clusters"]}|')
    lines.extend(["","阶段高点要求创近60日收盘新高、未来20日未再触及、未来60日内下跌至少15%，相隔至少60日。命中按高点前5日至后10日且不晚于低点的退出计算。未持仓也会错过高点。","","|板块|样本起点|最高收盘日|阶段高点数|E008命中|E008有效/成熟|空仓规则累计|持有累计|","|---|---|---|---:|---:|---:|---:|---:|"])
    for s in rows:
        if "exits" not in s:
            continue
        x=s["exits"]
        r=x["rules"].get("E008")
        lines.append("|"+"|".join([s["name"],x["start"],x["high"],str(len(x["peaks"])),str(r["hits"]) if r else "—",str(r["summary"]["wins"])+"/"+str(r["summary"]["n"]) if r else "—",frac(x.get("overlay",{}).get("total")),frac(x.get("hold",{}).get("total"))])+"|")
    lines.extend(["","### 逐年最高收盘日","","各年按实际覆盖区间取最高收盘日，允许观察跨年。单元格依次为日期、E008 在窗口内是否退出、假设提前知道最高日并在次日开盘退出的60日净优势。此为事后对照，不能据此交易。","","|板块|"+"|".join(str(i) for i in range(int(d[:4])-4,int(d[:4])+1))+"|","|---|"+"---|"*5])
    for s in rows:
        if "exits" not in s:
            continue
        years={int(y["year"]):y for y in s["exits"]["years"]}
        def summarize(y):
            if not y:
                return "—"
            if not y.get("hindsight"):
                return y["date"]+" / "+("未成熟" if not y["mature"] else "缺开盘")
            return y["date"]+" / "+("命中" if "E008" in y["hits"] else "未中")+" / "+frac(y["hindsight"]["edge"])
        lines.append("|"+s["name"]+"|"+"|".join(summarize(years.get(i)) for i in range(int(d[:4])-4,int(d[:4])+1))+"|")
    lines.extend(["","### P0.1 逐笔退出","","|板块|入场|平仓|交易净收益|继续持有60日|退出净优势|","|---|---|---|---:|---:|---:|"])
    for s in rows:
        for e in s.get("exits",{}).get("rules",{}).get("P0.1",{}).get("events",[]):
            w=e["windows"].get("60",{})
            lines.append("|"+"|".join([s["name"],e["entry"],e["exit"],frac(e["trade"]),frac(w.get("hold")),frac(w.get("edge"))])+"|")
    lines.extend(["","## 买入后哪天卖出有盈利","","次日开盘买入，第 k 个交易日后开盘退出，单边 0.1%。持有天数从 1 开始。盈利区间仅指所列交易日的开盘可实现正净收益，断开后重算。超过 120 日属于延长持有的假设。最高收益日需要事后才知道。","","|持有日|期间曾盈利 / 到期|当日盈利 / 到期|当日收益中位数|固定完整样本当日盈利|","|---|---:|---:|---:|---:|"])
    summary=report["profitWindows"].get("P0.1",{})
    for h,r in summary.get("fixed",{}).items():
        a=summary["firstBy"][h]
        b=summary["balanced"][h]
        lines.append(f'|{h}|{a["wins"]}/{a["n"]}|{r["wins"]}/{r["n"]}|{frac(r["median"])}|{b["wins"]}/{b["n"]}|')
    for key,title in (("P0.1","P0.1 模拟入场"),("anchors","指定历史窗口，独立于模型信号")):
        lines.extend(["","### "+title,"","|板块|信号日|买入|已观察天数|首次盈利|可盈利的持有日区间|事后最佳日 / 净收益|","|---|---|---|---:|---|---|---|"])
        for s in rows:
            for e in s.get("exits",{}).get("profit",{}).get(key,[]):
                first,best=e["first"],e["best"]
                intervals="、".join(str(a) if a==b else f"{a}–{b}" for a,b,_,_ in e["ranges"])
                lines.append("|"+"|".join([s["name"],e["signal"],e["entry"],str(e["observed"]),str(first["day"])+"日 "+first["date"] if first else "—",intervals or "—",str(best["day"])+"日 "+best["date"]+" / "+frac(best["net"]) if best else "—"])+"|")
    lines.extend(["","[研究口径](../radar/README.md) · [实验记录](radar-review.json) · [结构化摘要](radar.json)",""])
    return "\n".join(lines)
