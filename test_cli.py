import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parent


def run(*args):
    return subprocess.run([sys.executable,"ledger.py",*map(str,args)],cwd=HERE,capture_output=True,text=True)


class CoverageTests(unittest.TestCase):
    def test_current_join_and_gate(self):
        r=run("inventory.json","health.json","--at",36,"--gate")
        self.assertEqual(r.returncode,1,r.stderr)
        d=json.loads(r.stdout)["current"]
        a=d["assets"]
        self.assertEqual({k:v["classification"] for k,v in a.items()},
             {"demo-api":"stale_config","demo-archive":"offline","demo-laptop":"onboarding_grace",
              "demo-unknown":"unknown_inventory"})
        self.assertEqual((a["demo-api"]["inventory_id"],a["demo-api"]["health_id"]),("I2","H2"))
        self.assertEqual(d["rollouts"]["server"]["eligible"],2)

    def test_cutoff_bucket_no_future_leak(self):
        r=run("inventory.json","health.json","--at",36,"--bucket",15)
        d=json.loads(r.stdout)
        self.assertEqual([t["cutoff"] for t in d["trend"]],[0,15,30])
        self.assertEqual(d["trend"][1]["rollouts"]["server"]["coverage_ratio"],1)
        self.assertEqual(d["current"]["assets"]["demo-api"]["health_id"],"H2")
        later=json.loads(run("inventory.json","health.json","--at",50).stdout)
        self.assertEqual(later["current"]["assets"]["demo-api"]["classification"],"covered")
        self.assertEqual(later["current"]["assets"]["demo-laptop"]["classification"],"offline")

    def test_ambiguous_duplicate_is_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"bad.json"
            h=json.loads((HERE/"health.json").read_text())
            p.write_text(json.dumps(h+[{**h[0],"id":"H-duplicate"}]))
            r=run("inventory.json",p,"--at",10)
            self.assertEqual(r.returncode,2)
            self.assertIn("ambiguous duplicate",r.stderr)
