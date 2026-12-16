import unittest
from radar.exits import audit, alerts, event, major_peaks, overlay, window, combine
from radar.panel import environment, breadth
from radar.source import day
from radar.backtest import simulate

class ExitTests(unittest.TestCase):
    def test_no_future(self):
        c=[100.]*60+[110.,99.,97.]+[88.]*58+[135.]*180
        d=list(range(len(c)))
        self.assertEqual(major_peaks(c,60),[60])
        self.assertEqual(major_peaks(c[:120],60),[])
        self.assertEqual(alerts(c,60)[0],62)
        for n in (61,62,63,90,139,220):
            self.assertEqual(alerts(c[:n],60),[t for t in alerts(c,60) if t<n])
        o=c.copy()
        o[63]=96.
        e=event(d,o,c,63)
        self.assertEqual((e["signal"],e["exit"]),(62,63))
        self.assertFalse(e["windows"]["60"]["good"])
        self.assertTrue(e["windows"]["20"]["good"])
        self.assertIsNone(event(d[:63],o[:63],c[:63],63)["exit"])
        self.assertIsNone(window(o,c[:122],63,60))
        self.assertAlmostEqual(window(o,c,63,60)["edge"],.999**2-135/96)
        self.assertFalse(window([100.],[99.9],0,1)["good"])
    def test_overlay(self):
        d=list(range(160))
        o=[100.]*160
        c=[100.]*160
        c[123]=80
        self.assertAlmostEqual(overlay(d,o,c,60,{64})["total"],.999**3*100/80-1)
        self.assertAlmostEqual(overlay(d,o,c,60,set())["total"],-.001)
    def test_audit(self):
        d=[day("20220101",j) for j in range(300)]
        c=[100.]*60+[110.,99.,97.]+[88.]*237
        o=c.copy()
        o[63]=95.
        tests={k:simulate(d,o,c,c,60,k) for k in ("hold","P0.1","MA60")}
        x=audit(d,o,c,60,tests)
        self.assertEqual(x["peaks"][0]["hits"]["E008"]["lag"],3)
        self.assertTrue(x["peaks"][0]["hindsight"]["good"])
        self.assertEqual(x["years"][0]["date"],d[60])
        self.assertEqual(x["years"][0]["hindsight"],x["peaks"][0]["hindsight"])
        agg=combine([dict(start=d[60],exits=x,full=True)]*2,d)["E008"]
        self.assertEqual((agg["wins"],agg["clusters"],agg["hits"]),(2,1,2))
        y=audit(d,[None]*len(d),c,60,{})
        self.assertFalse(y["available"])
        self.assertIsNone(y["peaks"][0]["hindsight"])
    def test_lagged_environment(self):
        cal=[day("20260101",j) for j in range(100)]
        d=cal[-1]
        db=dict(cal=cal,sample={t:{"x":[.01,None]} for t in cal},
                rates={d:[2,8],cal[-2]:[2,2],cal[-22]:[2.1,2.1]},
                plans={"from":cal[0],"through":cal[-2],"events":[[d,"A"],[cal[-2],"x"],[cal[-3],"x"]]})
        x=environment(db,d,{"A":95,"x":5})
        self.assertAlmostEqual(x["changeBP"],-10)
        self.assertEqual(x["planShare"],.05)
        self.assertIsNone(breadth(db,d,{"x":100})["amountShare"])
        self.assertEqual(breadth(db,d,{"x":100})["ma60"],1.)

    def test_forward_is_immutable_and_does_not_backfill(self):
        from radar.exits import observe
        t="20261216"
        cal=[day(t,j) for j in range(61)]
        db={"prices":{"X":{d:[100,90] for d in cal}},"cal":[t]}
        ev=[{"signal":t}]
        rows=[{"code":"X","start":t,"exits":{"available":True,"rules":{"E008":{"events":ev}}}}]
        ledger={d:{} for d in cal}
        observe(db,rows,ledger,"2026-12-17T07:00:00+08:00")
        self.assertNotIn("exitWatch",ledger[t])
        out=observe(db,rows,ledger,"2026-12-16T18:00:00+08:00")
        self.assertEqual(out["horizons"]["60"]["pending"],1)
        self.assertIsNone(out["events"][0]["exit"])
        ev.clear()
        observe(db,rows,ledger,"2026-12-16T20:00:00+08:00")
        db["cal"]=cal
        out=observe(db,rows,ledger,"2027-02-15T18:00:00+08:00")
        self.assertEqual(out["events"][0]["exit"],cal[1])
        self.assertEqual(out["horizons"]["60"]["wins"],1)

    def test_profitable_intervals(self):
        from radar.profit import analyze,aggregate
        d=[day("20230101",j) for j in range(243)]
        o=[100.,100.,100.1,102.,103.,99.,101.]+[98.]*235+[500.]
        a=analyze(d,o,1,d[0])
        self.assertEqual([(i[0],i[1]) for i in a["ranges"]],[(2,3),(5,5)])
        self.assertEqual(a["best"]["day"],3)
        self.assertEqual(a["positive"],3)
        self.assertAlmostEqual(a["fixed"]["5"],1.01*.999**2-1)
        self.assertEqual(a["last"]["day"],5)
        self.assertTrue(a["complete"])
        b=analyze(d[:3],o[:3],1,d[0])
        self.assertIsNone(b["first"])
        self.assertFalse(b["complete"])
        agg=aggregate([{"exits":{"profit":{"P0.1":[a,b]}}}])["P0.1"]
        self.assertEqual(agg["pendingNoProfit"],1)
        self.assertEqual(agg["firstBy"]["20"],dict(n=1,wins=1))
        self.assertEqual(agg["fixed"]["20"]["wins"],0)

    def test_open_entry_has_no_exit_on_purchase_day(self):
        from radar.profit import analyze
        t=analyze(["20261214","20261215"],[90.,100.],1,"20261214")
        self.assertFalse(t["complete"])
        self.assertEqual((t["observed"],t["positive"],t["ranges"],t["best"]),(0,0,[],None))

    def test_refresh_context(self):
        from unittest.mock import patch
        from scripts.history_pack import context
        db={"cal":["20261215"]}
        rows=[[dict(date="20261215",**{"1w":1.1,"3m":1.3})],
              [dict(ann_date="20261214",proc="预案",ts_code="X")]]
        with patch("scripts.history_pack.query",side_effect=rows),patch("builtins.print"):
            self.assertEqual(context(db),{"rates","plans"})
        self.assertEqual(db["plans"]["events"],[("20261214","X")])
        self.assertEqual(db["rates"]["20261215"],[1.1,1.3])
