"""Offline integration tests. Use a fake CLI and an isolated permission store."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "skills/swarm/scripts/agy.py"
FAKE = r'''
import json, os, sys, time
from pathlib import Path
assert "--sandbox" in sys.argv and "--disable-slash-commands" in sys.argv
assert "SWARM_TEST_SECRET" not in os.environ
doc = json.loads(Path("task.json").read_text())
task = doc["task"]
logfile = Path(__file__).with_name("started")
with logfile.open("a") as log:
    print(task, os.getpid(), file=log)
if task == "wait":
    time.sleep(30)
if task.startswith("barrier-"):
    # Every worker must have started before any worker can finish successfully.
    deadline = time.monotonic() + 6
    while len(logfile.read_text().splitlines()) < int(task.split("-")[1]):
        if time.monotonic() >= deadline:
            sys.exit("barrier timed out")
        time.sleep(0.02)
if task == "quota":
    print(json.dumps({"status":"ERROR", "error":"429 RESOURCE_EXHAUSTED"}))
    sys.exit("ordinary warning")
files = {p: (text or "") + "完" for p, text in doc["write"].items()}
if task == "escape":
    files["outside"] = "rejected"
print(json.dumps({"status":"SUCCESS","response":json.dumps({"files": files})}))
'''


class BridgeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / "project"
        self.root.mkdir()
        self.out = self.home / "out"
        self.log = self.home / "started"
        fake = self.home / "agy"
        fake.write_text(f"#!{sys.executable}\n" + FAKE, encoding="utf-8")
        fake.chmod(0o700)
        self.kw = dict(cwd=self.root, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env={**os.environ, "PATH": f"{self.home}:{os.environ['PATH']}",
                            "SWARM_TEST_SECRET": "do-not-forward", "CODEX_HOME": str(self.home / "codex")})
        self.cmd = [sys.executable, str(SCRIPT)]
        self.run_cmd = [*self.cmd, "run", "--out", str(self.out)]
        self.plan = [{"name": "edit", "task": "edit", "write": ["old", "lib/new"], "read": ["api"]}]
        (self.root / "old").write_bytes(b"local\r\nedit")
        (self.root / "api").write_text("stable")

    def invoke(self, cmd, *, ok=True):
        result = subprocess.run(cmd, input=json.dumps(self.plan), timeout=12, **self.kw)
        self.assertEqual(result.returncode == 0, ok, (result.stdout, result.stderr))
        return result.stdout.strip()

    def check(self, ok=True):
        return self.invoke([*self.run_cmd, "--dry-run"], ok=ok)

    def launch(self, *args, ok=True):
        return self.invoke([*self.run_cmd, "--once", "--expect", self.check(), *args], ok=ok)

    def apply(self, ok=True):
        self.invoke([*self.cmd, "apply", str(self.out / "edit")], ok=ok)

    def test_auto_dispatch_reaches_twelve_concurrent_workers(self):
        self.plan = [{"name": f"job{i}", "task": "barrier-12", "write": [f"module{i}"]}
                     for i in range(12)]
        self.assertEqual(self.invoke([*self.cmd, "access", "allow"]), "allow")
        out = self.invoke([*self.run_cmd, "--expect", self.check()])
        results = [json.loads(line) for line in out.splitlines()]
        ready = [row for row in results if row["status"] == "review"]
        self.assertEqual(len(ready), 12)
        self.assertLess(max(r["started"] for r in ready), min(r["finished"] for r in ready))
        self.assertEqual(len(set(self.log.read_text().splitlines())), 12)

    def test_explicit_limit_is_optional_and_has_no_fixed_ceiling(self):
        for bad in ("0", "-1"):
            self.launch("--jobs", bad, ok=False)
        self.assertFalse(self.log.exists())
        self.launch("--jobs", "1000")
        self.assertEqual(len(self.log.read_text().splitlines()), 1)

    def test_only_failed_and_unsent_work_is_handed_back_on_quota_error(self):
        self.plan.extend([{"name": "second", "task": "quota", "write": ["b"]},
                          {"name": "third", "task": "pending", "write": ["c"]}])
        lines = self.launch("--jobs", "1", ok=False).splitlines()
        summary = json.loads(lines[-1])
        self.assertEqual((summary["status"], summary["target"]), ("handoff", "codex"))
        self.assertEqual(summary["failed"], ["second"])
        self.assertEqual(summary["not_started"], ["third"])
        self.assertEqual(len(self.log.read_text().splitlines()), 2)
        self.apply()

    def test_project_access_is_local_and_revocable(self):
        access = [*self.cmd, "access"]
        self.assertEqual(self.invoke(access), "ask")
        run = [*self.run_cmd, "--expect", self.check()]
        self.invoke(run, ok=False)
        self.assertEqual(self.invoke([*access, "allow"]), "allow")
        self.assertEqual(self.invoke(access), "allow")
        other = self.home / "other"
        other.mkdir()
        self.kw["cwd"] = other
        self.assertEqual(self.invoke(access), "ask")
        self.kw["cwd"] = self.root
        self.assertEqual(self.invoke([*access, "deny"]), "deny")
        self.invoke(run, ok=False)
        self.invoke([*run, "--once"], ok=False)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.invoke([*access, "reset"]), "ask")
        self.invoke([*run, "--once"])
        self.assertEqual(self.invoke(access), "ask")

    def test_git_origin_change_does_not_inherit_access(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.root, check=True)
        git("init", "-q")
        git("remote", "add", "origin", "https://example.invalid/a")
        self.invoke([*self.cmd, "access", "allow"])
        git("remote", "set-url", "origin", "https://example.invalid/b")
        self.assertEqual(self.invoke([*self.cmd, "access"]), "ask")
        self.invoke([*self.run_cmd, "--expect", self.check()], ok=False)
        self.assertFalse(self.log.exists())

    def test_review_before_apply(self):
        self.launch()
        self.assertEqual((self.root / "old").read_bytes(), b"local\r\nedit")
        self.assertFalse((self.root / "lib").exists())
        self.apply()
        self.assertEqual((self.root / "old").read_bytes(), "local\r\nedit完".encode())
        self.assertEqual((self.root / "lib/new").read_text(), "完")
        self.apply(ok=False)

    def test_bad_plan_never_dispatches(self):
        (self.root / "link").symlink_to(self.root / "old")
        for path in ("../x", "/tmp/x", ".git/config", ".env", "prod.log", "link", "OLD", "lib", "api"):
            with self.subTest(path=path):
                self.plan[1:] = [{"name": "two", "task": "two", "write": [path]}]
                self.check(ok=False)
        self.assertFalse(self.log.exists())
        self.assertFalse(self.out.exists())

    def test_preflight_binds_actual_input(self):
        key = self.check()
        (self.root / "api").write_text("changed")
        self.invoke([*self.run_cmd, "--once", "--expect", key], ok=False)
        (self.root / "api").write_text("stable")
        self.plan[0]["task"] = "different"
        self.invoke([*self.run_cmd, "--once", "--expect", key], ok=False)
        self.assertFalse(self.log.exists())

    def test_context_target_or_patch_drift_blocks_entire_apply(self):
        self.launch()
        for path in (self.root / "api", self.root / "old", self.out / "edit/changes.patch"):
            before = path.read_bytes()
            path.write_bytes(b"concurrent edit")
            self.apply(ok=False)
            self.assertEqual(path.read_bytes(), b"concurrent edit")
            self.assertFalse((self.root / "lib").exists())
            path.write_bytes(before)

    def test_failed_peer_does_not_discard_good_patch(self):
        self.plan.append({"name": "bad", "task": "escape", "write": ["other"]})
        result = self.launch(ok=False)
        self.assertEqual(json.loads(result.splitlines()[-1])["failed"], ["bad"])
        self.assertFalse((self.out / "bad/changes.patch").exists())
        self.assertFalse((self.root / "outside").exists())
        self.apply()

    def test_git_subdirectory_is_rejected(self):
        subprocess.run(["git", "init", "-q", str(self.home)], check=True)
        self.check(ok=False)
        self.assertFalse(self.log.exists())

    def test_timeout(self):
        self.plan[0]["task"] = "wait"
        self.launch("--timeout", "1", ok=False)
        meta = json.loads((self.out / "edit/result.json").read_text())
        self.assertIn("timed out", meta["error"])
        self.assertFalse((self.out / "edit/changes.patch").exists())

    def test_interrupt_stops_active_worker_and_skips_queue(self):
        self.plan.insert(0, {"name": "slow", "task": "wait", "write": ["slow"]})
        cmd = [*self.run_cmd, "--once", "--jobs", "1", "--expect", self.check(), "--timeout", "3"]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, **self.kw) as proc:
            proc.stdin.write(json.dumps(self.plan))
            proc.stdin.close()
            proc.stdin = None
            deadline = time.monotonic() + 4
            while not self.log.exists() or not self.log.read_text():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(0.02)
            proc.send_signal(signal.SIGINT)
            proc.communicate(timeout=4)
            self.assertEqual(proc.returncode, 130)
        task, pid = self.log.read_text().split()
        self.assertEqual(task, "wait")
        with self.assertRaises(ProcessLookupError):
            os.kill(int(pid), 0)
        self.assertFalse((self.out / "edit").exists())
