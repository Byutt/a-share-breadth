import unittest, tempfile, os, json
from pathlib import Path
from unittest.mock import patch
from radar.models import score, grade, DIMS
from radar.backtest import forward,simulate, metrics, dip, outcomes, rank
from radar.source import day, valid, save_cache, open_cache, UNIVERSE
from radar.panel import consensus, constituents, breadth
from radar.publish import sector, generate

class Tests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual([grade(x) for x in (90,89.99,80,65,50,49.9)],list("SAABCD"))
    def test_rules(self):
        x=dict.fromkeys(DIMS,100)
        self.assertEqual(score("V1",x)["grade"],"A")
        self.assertEqual(score("V2",x,True)["position"],.8)
        self.assertEqual(score("V1",x,True,True)["grade"],"B")
        self.assertIsNone(score("V1",x,veto=True)["score"])
        for k in ("valuation","earnings"):
            self.assertIsNone(score("V1",{**x,k:None})["score"])
        self.assertIsNone(score("V1",dict(list(x.items())[:3]))["score"])
    def test_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,TUSHARE_TOKEN="unit-test"),patch("radar.source.CACHE",Path(tmp)/"x"):
            save_cache({"a":"private marker"})
            self.assertNotIn(b"private marker",(Path(tmp)/"x").read_bytes())
            self.assertEqual(open_cache()["a"],"private marker")
            os.environ["TUSHARE_TOKEN"]="rotated"
            with patch("builtins.print"):
                self.assertFalse(open_cache())
    def test_fills(self):
        d=[day("20200101",i) for i in range(183)]
        c=[100.]*40+[60.]*20+[75.]*123
        b=[100.]*183
        o=c.copy()
        o[61]=80
        self.assertTrue(dip(c,b,60))
        s=simulate(d,o,c,b,60,"P0.1")
        self.assertEqual(s["signals"][0]["entry"],d[61])
        self.assertEqual(s["signals"][0]["exit"],d[181])
        self.assertAlmostEqual(s["total"],75/80*.999**2-1)
        self.assertIsNone(simulate(d,o,c,b,60,"V1"))
        self.assertEqual(outcomes(d,o,c,b,180,b)["windows"],{})
        self.assertAlmostEqual(metrics([.9,1.1,.88])["drawdown"],-.2)
    def test_inputs(self):
        self.assertFalse(valid(dict(ts_code="x",trade_date="a",open=1,high=2,low=1,close=3,pre_close=2),"x",{"a"}))
        self.assertFalse(valid(dict(ts_code="x",trade_date="a",open=1,high=2,low=1,close=float('nan'),pre_close=2),"x",{"a"}))
        self.assertEqual(constituents({"weights":{"x":{"20261201":{"A":1}}}},"x","20261201")[1],{})
    def test_same_horizon(self):
        w={str(x):10 for x in range(10)}
        def rows(n,t):
            return [[s,o,"2027Q4",n,t] for s in w for o in ("a","b")]
        db={"reports":{"20260801":rows(10,"20260802"),"20261201":rows(9,"20261202"),"20261212":rows(30,"20261216")},"through":"20261215"}
        self.assertAlmostEqual(consensus(db,"20261215",w)["revision"],-.1)
    def test_no_stale_earnings(self):
        w={str(x):10 for x in range(10)}
        repeated=[[s,o,"2027Q4",10,"20260901"] for s in w for o in ("a","b")]
        db={"reports":{"20260901":repeated},"through":"20261215"}
        self.assertIsNone(consensus(db,"20261215",w)["revision"])
    def test_observation_cutoff(self):
        dates=[day("20230101",n) for n in range(61)]
        x=[1.]*61
        entry={"version":"r","observed":"2023-01-01T17:00:00+08:00","rows":{"s":{"models":{"V1":{"coverage":100,"position":.5}}}}}
        ledger={t:entry for t in dates}
        self.assertEqual(forward(dates,x,x,x,"s",ledger,"r","V1")["entries"],1)
        ledger[dates[0]]={**entry,"observed":"2023-01-02T09:30:00+08:00"}
        self.assertIsNone(forward(dates,x,x,x,"s",ledger,"r","V1"))
    def test_publish(self):
        cal=[day("20230101",i) for i in range(1450)]
        p={d:[100,100,100] for d in cal}
        db=dict(cal=cal,prices={k:p.copy() for k in UNIVERSE},
                issues={k:dict(gaps=[],breaks=[]) for k in UNIVERSE})
        db["prices"]["000688.SH"].pop(cal[-160])
        s=sector(db,"000688.SH","20211215")
        self.assertEqual(s["sessions"],99)
        with tempfile.TemporaryDirectory() as tmp,patch("radar.publish.ROOT",Path(tmp)),patch("radar.publish.OUT",Path(tmp)/"radar.json"):
            with patch("builtins.print"):
                generate(db)
                from validate_factors import validate
                validate(Path(tmp))
            data=json.loads((Path(tmp)/"radar.json").read_text())
            self.assertEqual(len(data["sectors"]),9)
            self.assertGreaterEqual(data["sectors"][1]["fromDate"],"20230807")
            self.assertFalse(any("prices" in p.read_text() for p in Path(tmp).iterdir()))
