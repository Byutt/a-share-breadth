import unittest
from radar.lab import trial,paired,forward,reversal,trigger,basket,CODES,VERSION,sign_test
from radar.source import BENCH,day

def sample(n=280):
    dates=[day("20261216",j) for j in range(n)]
    db=dict(cal=dates,prices={k:{t:[100.,100.] for t in dates} for k in CODES+(BENCH,)})
    return db,dates,db["prices"][CODES[0]]

class LabTests(unittest.TestCase):
    def test_matched_execution(self):
        db,d,px=sample()
        px[d[5]]=[90.,104.]
        px[d[6]]=[105.,87.]
        px[d[21]]=[113.,140.]
        row=trial(db,CODES[0],0)
        self.assertTrue(row["passed"])
        r=row["windows"]["20"]
        self.assertAlmostEqual(r["selected"],113/105*.999**2-1)
        self.assertAlmostEqual(r["original"],113/100*.999**2-1)
        self.assertEqual(r["filterGain"],0.)
        self.assertEqual(row["delayedEntry"],d[6])
        px[d[5]][1]=99.
        skip=trial(db,CODES[0],0)
        self.assertFalse(skip["passed"])
        self.assertEqual(skip["windows"]["20"]["selected"],0)
        self.assertEqual(paired([skip],d)["missed"],1)
        db["cal"]=d[:21]
        self.assertFalse(trial(db,CODES[0],0)["windows"])
    def test_waves_are_not_trades(self):
        db,d,p=sample()
        p[d[41]][0]=130.
        a,b,c=[trial(db,CODES[0],j) for j in (0,19,20)]
        x=paired([a,b,c,c],d)
        self.assertEqual((x["n"],x["dates"],x["wave"]["n"]),(4,3,2))
        self.assertEqual(x["groups"][0]["last"],d[19])
        self.assertEqual(len(x["wave"]["omitWave"]),2)
        self.assertAlmostEqual(x["wave"]["omitWave"][0]["gain"],x["groups"][1]["gain"])
        self.assertEqual(sign_test([0,1,1])["adjusted"],.75)
    def test_synchronization(self):
        db,d,p=sample()
        flags={t:{k:False for k in CODES} for t in d}
        for k in CODES[:2]:
            flags[d[6]][k]=True
        self.assertFalse(trigger(db,flags,6)["raw"])
        db["prices"][BENCH][d[6]][1]=101
        self.assertTrue(trigger(db,flags,6)["raw"])
        flags[d[4]]={k:False for k in CODES[:5]}
        self.assertIsNone(trigger(db,flags,6))
        p[d[67]][0]=108.
        self.assertAlmostEqual(basket(db,6,CODES)["net"],1.01*.999**2-1)
        self.assertIsNone(basket(db,len(d)-61,CODES))
    def test_no_lookahead_or_double_count(self):
        db,d,p=sample()
        for i in (80,82,150):
            for k in CODES+(BENCH,):
                db["prices"][k][d[i]][1]=101.
        x=reversal(db,d[0])
        self.assertEqual([e["signal"] for e in x["events"]],[d[80],d[150]])
        db["cal"]=d[:81]
        x=reversal(db,d[0])
        self.assertTrue(x["today"]["accepted"])
        self.assertEqual(x["summary"]["pending"],1)
    def test_same_day_capture(self):
        db,d,p=sample()
        ledger={t:{} for t in d}
        rows=[dict(code=CODES[0],price=dict(signal=True),tests={"P0.1":dict(position=0.)})]
        db["cal"]=d[:1]
        forward(db,ledger,"2026-12-17T10:00:00+08:00",rows,None)
        self.assertNotIn("entryWatch",ledger[d[0]])
        forward(db,ledger,"2026-12-16T17:10:00+08:00",rows,None)
        forward(db,ledger,"2026-12-16T18:35:00+08:00",[],None)
        self.assertEqual(ledger[d[0]]["entryWatch"]["candidates"],[CODES[0]])
        db["cal"]=d[:22]
        self.assertEqual(forward(db,ledger,"",[],None)["missingConfirm"],1)
        db["cal"]=d[:6]
        p[d[5]][1]=105.
        forward(db,ledger,"2026-12-21T17:10:00+08:00",[],None)
        p[d[5]][1]=80.
        db["cal"]=d[:22]
        self.assertEqual(forward(db,ledger,"",[],None)["E009"]["passed"],1)

    def test_anchor_blocked_by_an_existing_signal(self):
        from unittest.mock import patch
        db,d,p=sample()
        for j in (65,80):
            for k in CODES+(BENCH,):
                db["prices"][k][d[j]][1]=101.
        with patch("radar.lab.ANCHORS",(d[80],)):
            x=reversal(db,d[0])
        rec=x["anchors"][d[80]]
        self.assertEqual(rec["gap"],15)
        self.assertEqual(rec["blockedBy"],d[65])
        self.assertTrue(rec["alreadyHeld"])
        self.assertIsNone(rec["signal"])
        self.assertNotIn("test",x["background"])
