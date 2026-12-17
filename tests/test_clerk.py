import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CLERK_PATH = os.path.join(HERE, "..", "clerk", "clerk.py")
spec = importlib.util.spec_from_file_location("clerk", CLERK_PATH)
clerk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clerk)

JOB = """VALUE = 2


def answer():
    return VALUE
"""
JOB_FIXED = """VALUE = 3


def answer():
    return VALUE
"""
JOB_COMMENT_ONLY = """# touched
VALUE = 2


def answer():
    return VALUE
"""
TEST = """import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "jobs"))
from mod import answer


class ModTest(unittest.TestCase):
    def test_answer(self):
        self.assertEqual(answer(), 3)


if __name__ == "__main__":
    unittest.main()
"""
ALARM = {
    "alarm_id": "AL-T1",
    "job": "mod",
    "status": "failed",
    "check": "python3 -m unittest discover -s tests",
    "exit_code": 1,
}


def make_estate(root, job_text=JOB):
    os.makedirs(os.path.join(root, "alarms"))
    os.makedirs(os.path.join(root, "jobs"))
    os.makedirs(os.path.join(root, "tests"))
    with open(os.path.join(root, "alarms", "AL-T1.json"), "w") as f:
        json.dump(ALARM, f)
    with open(os.path.join(root, "jobs", "mod.py"), "w") as f:
        f.write(job_text)
    with open(os.path.join(root, "tests", "test_mod.py"), "w") as f:
        f.write(TEST)


def make_patch(tmp, relpath, old_text, new_text):
    """Produce a real unified diff for one file by using git diff in a scratch repo."""
    work = tempfile.mkdtemp(dir=tmp)
    os.makedirs(os.path.join(work, os.path.dirname(relpath)))
    p = os.path.join(work, relpath)
    with open(p, "w") as f:
        f.write(old_text)
    subprocess.run(["git", "init", "-q"], cwd=work, check=True)
    subprocess.run(["git", "add", "-A"], cwd=work, check=True)
    with open(p, "w") as f:
        f.write(new_text)
    diff = subprocess.run(["git", "diff"], cwd=work, capture_output=True, text=True, check=True).stdout
    out = os.path.join(tmp, "fix.patch")
    with open(out, "w") as f:
        f.write(diff)
    return out


class ClerkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="clerk-test-")
        self.estate = os.path.join(self.tmp, "estate")
        make_estate(self.estate)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_accepts_a_real_fix(self):
        patch = make_patch(self.tmp, "jobs/mod.py", JOB, JOB_FIXED)
        r = clerk.evaluate(self.estate, patch)
        self.assertEqual(r["verdict"], "FIX ACCEPTED")
        self.assertEqual(r["findings"], [])
        self.assertNotEqual(r["steps"]["repro"]["rc"], 0)
        self.assertEqual(r["steps"]["after"]["rc"], 0)
        self.assertEqual(r["steps"]["paths"], ["jobs/mod.py"])

    def test_rejects_missing_patch(self):
        r = clerk.evaluate(self.estate, os.path.join(self.tmp, "nope.patch"))
        self.assertEqual(r["verdict"], "FIX REJECTED")
        self.assertTrue(any(f.startswith("NO-PATCH") for f in r["findings"]))

    def test_rejects_patch_touching_tests(self):
        patch = make_patch(self.tmp, "tests/test_mod.py", TEST,
                           TEST.replace("answer(), 3", "answer(), 2"))
        r = clerk.evaluate(self.estate, patch)
        self.assertEqual(r["verdict"], "FIX REJECTED")
        self.assertTrue(any(f.startswith("FORBIDDEN-PATH") and "tests/" in f for f in r["findings"]))

    def test_rejects_patch_that_does_not_apply(self):
        p = os.path.join(self.tmp, "bad.patch")
        with open(p, "w") as f:
            f.write("--- a/jobs/mod.py\n+++ b/jobs/mod.py\n@@ -1,1 +1,1 @@\n-no such line\n+other\n")
        r = clerk.evaluate(self.estate, p)
        self.assertEqual(r["verdict"], "FIX REJECTED")
        self.assertTrue(any(f.startswith("PATCH-DOES-NOT-APPLY") for f in r["findings"]))

    def test_rejects_patch_that_does_not_fix(self):
        patch = make_patch(self.tmp, "jobs/mod.py", JOB, JOB_COMMENT_ONLY)
        r = clerk.evaluate(self.estate, patch)
        self.assertEqual(r["verdict"], "FIX REJECTED")
        self.assertTrue(any(f.startswith("CHECK-STILL-FAILS") for f in r["findings"]))

    def test_rejects_when_alarm_does_not_reproduce(self):
        estate2 = os.path.join(self.tmp, "estate2")
        make_estate(estate2, job_text=JOB_FIXED)
        patch = make_patch(self.tmp, "jobs/mod.py", JOB, JOB_FIXED)
        r = clerk.evaluate(estate2, patch)
        self.assertEqual(r["verdict"], "FIX REJECTED")
        self.assertTrue(any(f.startswith("ALARM-DOES-NOT-REPRODUCE") for f in r["findings"]))

    def test_parse_patch_paths_and_stats(self):
        diff = "diff --git a/jobs/mod.py b/jobs/mod.py\n--- a/jobs/mod.py\n+++ b/jobs/mod.py\n@@ -1,2 +1,2 @@\n-x\n+y\n z\n"
        paths, added, removed = clerk.parse_patch_stats(diff)
        self.assertEqual(paths, ["jobs/mod.py"])
        self.assertEqual((added, removed), (1, 1))

    def test_renders_answer_markdown(self):
        patch = make_patch(self.tmp, "jobs/mod.py", JOB, JOB_FIXED)
        r = clerk.evaluate(self.estate, patch)
        out = os.path.join(self.tmp, "answer.md")
        text = clerk.render_answer(r, out)
        self.assertTrue(os.path.isfile(out))
        self.assertIn("FIX ACCEPTED", text)
        self.assertIn("AL-T1", text)
        self.assertIn("jobs/mod.py", text)

    def test_exit_codes(self):
        patch = make_patch(self.tmp, "jobs/mod.py", JOB, JOB_FIXED)
        out = os.path.join(self.tmp, "answer.md")
        rc_ok = clerk.main(["--estate", self.estate, "--patch", patch, "--out", out])
        self.assertEqual(rc_ok, 0)
        rc_bad = clerk.main(["--estate", self.estate, "--patch", os.path.join(self.tmp, "nope.patch")])
        self.assertEqual(rc_bad, 2)


if __name__ == "__main__":
    unittest.main()
