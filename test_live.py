"""Exercise actual records arriving while the CLI is still running."""
import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
from threading import Thread
import unittest

HERE = Path(__file__).resolve().parent


class LiveTest(unittest.TestCase):
    def setUp(self):
        self.proc = subprocess.Popen([sys.executable,"live.py",*[]],cwd=HERE,
                                     stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        self.queue = Queue()

        def read():
            for line in self.proc.stdout:
                self.queue.put(json.loads(line))

        Thread(target=read,daemon=True).start()

        def cleanup():
            if self.proc.poll() is None:
                self.proc.terminate()
                self.proc.wait(timeout=4)
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc.stderr.close()

        self.addCleanup(cleanup)
        self.assertEqual(self.queue.get(timeout=5)["status"],"ready")

    def feed(self,value):
        self.proc.stdin.write(json.dumps(value)+"\n")
        self.proc.stdin.flush()
        return self.queue.get(timeout=5)

    def finish(self):
        self.proc.stdin.close()
        self.assertEqual(self.queue.get(timeout=5)["status"],"stopped")
        return self.proc.wait(timeout=5)

    def test_live_arrivals_and_rejection(self):
        inventory=json.loads((HERE/"inventory.json").read_text())
        health=json.loads((HERE/"health.json").read_text())
        first=self.feed({"feed":"inventory","record":inventory[0]})
        self.assertEqual(first["report"]["assets"]["demo-api"]["classification"],"onboarding_grace")
        second=self.feed({"feed":"health","record":health[0]})
        self.assertEqual(second["report"]["assets"]["demo-api"]["classification"],"covered")
        self.assertEqual(self.feed({"feed":"health","record":health[0]})["status"],"rejected")
        tick=self.feed({"feed":"tick","at":25})
        self.assertEqual(tick["report"]["assets"]["demo-api"]["classification"],"offline")
        self.assertEqual(tick["report"]["assets"]["demo-api"]["health_id"],"H1")
        self.assertEqual(self.finish(),2)
