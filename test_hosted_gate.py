"""Verify the real CLI contract with disposable, fictional endpoint snapshots."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
INVENTORY = {
    "id": "CI-I1", "asset": "ci-test-service", "minute": 0,
    "category": "server", "enrolled": 0, "required_config": 2, "active": True,
}
HEALTH = {"id": "CI-H1", "asset": "ci-test-service", "minute": 10, "config": 2}


class HostedGateTests(unittest.TestCase):
    def run_gate(self, heartbeats, cutoff=20):
        with TemporaryDirectory() as work:
            inv, health = (Path(work) / f for f in ("inventory.json", "health.json"))
            inv.write_text(json.dumps([INVENTORY]), encoding="utf-8")
            health.write_text(json.dumps(heartbeats), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(HERE / "ledger.py"), str(inv), str(health),
                 "--at", str(cutoff), "--gate"],
                check=False, capture_output=True, text=True, timeout=10,
            )

    def classification(self, result):
        return json.loads(result.stdout)["current"]["assets"]["ci-test-service"]["classification"]

    def test_fresh_at_limit_passes_and_exposes_evidence(self):
        result = self.run_gate([HEALTH])
        self.assertEqual(result.returncode, 0, result.stderr)
        current = json.loads(result.stdout)["current"]
        self.assertEqual(self.classification(result), "covered")
        self.assertEqual(current["assets"]["ci-test-service"]["health_id"], "CI-H1")
        self.assertEqual(current["rollouts"]["server"]["coverage_ratio"], 1)

    def test_outdated_version_blocks_and_updated_report_recovers(self):
        stale = {**HEALTH, "config": 1}
        result = self.run_gate([stale])
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.classification(result), "stale_config")
        fresh = {**HEALTH, "id": "CI-H2", "minute": 19}
        result = self.run_gate([stale, fresh])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.classification(result), "covered")

    def test_stale_heartbeat_blocks_even_with_latest_configuration(self):
        result = self.run_gate([HEALTH], cutoff=21)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.classification(result), "offline")

    def test_rejects_ambiguous_evidence_without_issuing_a_verdict(self):
        result = self.run_gate([HEALTH, {**HEALTH, "id": "CI-H2"}])
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("ambiguous duplicate", result.stderr)
