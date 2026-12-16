import unittest
from unittest.mock import patch
from radar.source import day,BENCH
from radar.factor_lab import prepare,fundamental,flags,compare,outcomes,evaluate
from scripts.forecast_pack import spans,capture
from radar.lab import CODES

class FactorTests(unittest.TestCase):
    def setUp(self):
        self.d="20261216"
        self.w={str(i):10 for i in range(10)}
        self.days=[day(self.d,-k) for k in range(210,0,-1)]
        self.arc=dict(reports={t:[["z","q","2028Q4",1,t]] for t in self.days},
                      ttm={self.d:dict.fromkeys(self.w,25)},caps={self.d:dict.fromkeys(self.w,180)})
        for i,n in ((0,10),(120,9)):
            t=self.days[i]
            self.arc["reports"][t]+=[[s,org,"2027Q4",n,t] for s in self.w for org in ("a","b")]
    def test_late_and_boundary(self):
        self.arc["reports"][self.days[-1]].extend([[s,"a","2027Q4",50,self.d] for s in self.w])
        self.arc["reports"][self.days[119]]+=[[s,"b","2027Q4",1,self.days[120]] for s in self.w]
        info=prepare(self.d,self.arc)
        self.assertEqual(info["excludedLate"],20)
        x=fundamental(info,self.w)
        self.assertAlmostEqual(x["revision"],-.10)
        self.assertAlmostEqual(x["stress"],25.)
        self.assertAlmostEqual(x["trailing"],25.)
        self.assertAlmostEqual(x["forward"],20.)
    def test_pressure_equality_roundoff(self):
        self.assertTrue(flags(None,None,None,None,25.000000000000004,25.)["E005"])
        self.assertFalse(flags(None,None,None,None,25.0001,25.)["E005"])
    def test_same_basket_and_missing(self):
        for k in ("0","1","2"):
            self.arc["ttm"][self.d][k]=None
        x=fundamental(prepare(self.d,self.arc),self.w)
        self.assertIsNone(x["stress"])
        self.assertIsNotNone(x["revision"])
        self.arc["reports"].pop(self.days[80])
        self.assertIsNone(fundamental(prepare(self.d,self.arc),self.w)["revision"])
    def test_day_duplicates_and_cutoffs(self):
        self.arc["reports"][self.days[120]]+=[["0","a","2027Q4",11,self.days[120]]]*5
        x=prepare(self.d,self.arc)
        self.assertAlmostEqual(x["revisions"]["0"],-.05)
        self.assertEqual(flags(-.1,.15,-.01,-.2,25,25),
                         dict(E001=True,E002=True,E003=True,E004=False,E005=True))
        self.assertTrue(all(v is None for v in flags(*([None]*6)).values()))
    def test_outcome_timing(self):
        cal=[day(self.d,k) for k in range(22)]
        p={t:[100,100] for t in cal}
        p[cal[0]]=[40,20]
        p[cal[10]]=[100,80]
        p[cal[-1]]=[120,10]
        db={"cal":cal,"prices":{"X":p,BENCH:p}}
        x=outcomes(db,dict(code="X",signal=cal[0]),{t:i for i,t in enumerate(cal)})
        self.assertEqual(list(x),["20"])
        self.assertAlmostEqual(x["20"]["net"],1.2*.999**2-1)
        self.assertAlmostEqual(x["20"]["drawdown"],.8*.999-1)
    def test_missing_is_not_cash(self):
        rows=[dict(signal=t,flags={"E001":flag},outcomes={"120":dict(net=n,drawdown=-.1,excess=n)}) for t,n,flag in
             [("a",-.1,True),("b",.2,False),("c",.8,None)]]
        x=compare(rows,{"a":0,"b":15,"c":35},"E001")
        self.assertEqual((x["missing"],x["comparable"],x["waves"]),(1,2,1))
        self.assertAlmostEqual(x["screened"],.1)
        self.assertAlmostEqual(x["waveGain"],.05)
    def test_accepted_only_on_recorded_session(self):
        cal=[day(self.d,k) for k in range(-30,1)]
        code=CODES[0]
        db=dict(cal=cal,prices={k:{t:[100,100] for t in cal} for k in (code,BENCH)})
        now="2026-12-16T17:10:00+08:00"
        ledger={self.d:dict(entryWatch=dict(observed=now,candidates=[code]))}
        a=evaluate(db,{"entries":[]},ledger,"2026-12-17T08:00:00+08:00")
        self.assertFalse(a["forward"]["entries"])
        b=evaluate(db,{"entries":[]},ledger,now)
        self.assertEqual(b["forward"]["tests"]["E001"]["pending"],1)
        self.assertNotIn("caps",b["forward"]["entries"][0])
    def test_split_repeated_page(self):
        self.assertEqual([len(x) for x in spans(self.days[:30])],[28,2])
        a={"reports":{}}
        with patch("scripts.forecast_pack.reports",side_effect=[ValueError("pagination repeated"),None,None]):
            capture(a,self.days[:2])
        self.assertEqual(set(a["reports"]),set(self.days[:2]))

    def test_consecutive_windows(self):
        from radar.rolling import eligible_days
        self.assertEqual(eligible_days([self.d],self.arc["reports"]),[self.d])
        del self.arc["reports"][self.days[70]]
        self.assertEqual(eligible_days([self.d],self.arc["reports"]),[])

    def test_calendar_peers_and_lockout(self):
        from radar.rolling import scan
        from radar.factor_lab import VERSION
        code,peer=CODES[0],CODES[1]
        days=[day(self.d,k) for k in range(-210,242)]
        cal=days[210:]
        cache={t:{code:-.11,peer:0.02} for t in cal}
        db=dict(cal=cal,prices={k:{d:[100,100] for d in cal} for k in (code,peer,BENCH)},
                forecastArchive={"reports":dict.fromkeys(days,[])},rollingRevision={VERSION:cache})
        db["prices"][code][cal[121]][0]=80.
        x=scan(db,self.d)["tests"]["E001"]
        self.assertEqual((x["n"],x["pending"],x["waves"],x["matched"]),(2,1,2,2))
        self.assertEqual(x["events"][1]["signal"],cal[120])
        self.assertAlmostEqual(x["events"][0]["result"]["net"],.8*.999**2-1)

    def test_scan_forward_uses_original_alert_only(self):
        from radar.rolling import prospective
        code=CODES[0]
        cal=[day(self.d,j) for j in range(122)]
        db=dict(cal=cal,prices={k:{t:[100.,100.] for t in cal} for k in (code,BENCH)})
        ledger={self.d:{}}
        x=dict(asof=self.d,days=[self.d],tests={"E001":{"events":[dict(code=code,signal=self.d,revision=-.11)]}})
        prospective(db,x,ledger,"2026-12-17T08:00:00+08:00")
        self.assertEqual(x["forward"]["observed"],0)
        prospective(db,x,ledger,"2026-12-16T17:00:00+08:00")
        x["tests"]["E001"]["events"]=[]
        prospective(db,x,ledger,"2026-12-16T18:35:00+08:00")
        self.assertEqual(x["forward"]["tests"]["E001"]["n"],1)
