#!/usr/bin/env python3
"""The Night Mechanic - the Clerk gate.

The Medic is a model in a sandbox and its patch is only a claim. The Clerk is
plain Python: no model, no network. It opens the alarm, reproduces the failure
on a clean copy of the estate, applies the Medic's patch to another clean copy,
and re-runs the same check itself.

Exit 0 = the fix is accepted. Exit 2 = the fix is rejected (findings in the answer).
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

ALLOWED_PREFIXES = ("jobs/", "lib/")
FORBIDDEN_PREFIXES = ("tests/", "alarms/", "bin/")


def parse_patch_paths(patch_text):
    """Every file path named in a unified diff, without the a/ b/ prefixes."""
    paths = set()
    for line in patch_text.splitlines():
        if line.startswith("+++ ") or line.startswith("--- "):
            p = line[4:].split("\t")[0].strip()
            if p == "/dev/null":
                continue
            if p.startswith("a/") or p.startswith("b/"):
                p = p[2:]
            paths.add(p)
    return sorted(paths)


def parse_patch_stats(patch_text):
    """(files touched, lines added, lines removed) from a unified diff."""
    paths = parse_patch_paths(patch_text)
    added = sum(1 for l in patch_text.splitlines() if l.startswith("+") and not l.startswith("+++"))
    removed = sum(1 for l in patch_text.splitlines() if l.startswith("-") and not l.startswith("---"))
    return paths, added, removed


def run_check(root, check_cmd, timeout=120):
    """Run the alarm's check command in `root`; collect exit code and test count."""
    argv = shlex.split(check_cmd)
    try:
        p = subprocess.run(argv, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=timeout)
        out = p.stdout or ""
        rc = p.returncode
    except Exception as e:  # check command itself is broken
        out = str(e)
        rc = 127
    m = re.search(r"Ran (\d+) tests?", out)
    tests = int(m.group(1)) if m else None
    ok = re.search(r"^OK\b", out, re.M) is not None
    tail = "\n".join(out.strip().splitlines()[-12:])
    return {"rc": rc, "tests": tests, "ok": ok, "tail": tail}


def find_alarm(estate_dir, alarm_path=None):
    if alarm_path:
        with open(alarm_path) as f:
            return json.load(f)
    d = os.path.join(estate_dir, "alarms")
    names = sorted(n for n in os.listdir(d) if n.endswith(".json"))
    if not names:
        raise SystemExit("no alarm file under %s" % d)
    with open(os.path.join(d, names[0])) as f:
        return json.load(f)


def evaluate(estate_dir, patch_path, alarm_path=None):
    alarm = find_alarm(estate_dir, alarm_path)
    check = alarm["check"]
    findings = []
    steps = {
        "alarm_id": alarm.get("alarm_id"),
        "job": alarm.get("job"),
        "check": check,
        "patch_path": patch_path,
        "repro": None, "after": None, "paths": [], "added": 0, "removed": 0,
        "patch_text": "",
    }
    tmp = tempfile.mkdtemp(prefix="mechanic-clerk-")
    try:
        # 1. reproduce the alarm on a clean copy of the estate
        clean = os.path.join(tmp, "clean")
        shutil.copytree(estate_dir, clean)
        for r, d, fs in os.walk(clean):
            for n in fs:
                try:
                    os.chmod(os.path.join(r, n), 0o644)
                except OSError:
                    pass
        rep = run_check(clean, check)
        steps["repro"] = rep
        if rep["rc"] == 0:
            findings.append("ALARM-DOES-NOT-REPRODUCE: clean estate passed the check (rc 0); nothing to fix")
        elif rep["tests"] is None:
            findings.append("ALARM-CHECK-DID-NOT-RUN: %s exited %s without a unittest summary" % (check, rep["rc"]))

        # 2. read the patch
        if not patch_path or not os.path.isfile(patch_path):
            findings.append("NO-PATCH: the Medic left no patch")
            patch_text = ""
        else:
            with open(patch_path, errors="replace") as f:
                patch_text = f.read()
        steps["patch_text"] = patch_text
        paths, added, removed = parse_patch_stats(patch_text)
        steps["paths"], steps["added"], steps["removed"] = paths, added, removed
        if patch_text and not paths:
            findings.append("EMPTY-PATCH: the patch names no files")

        # 3. the patch may only touch the allowed change zone
        for p in paths:
            if p.startswith("/") or ".." in p.split("/"):
                findings.append("FORBIDDEN-PATH: %s escapes the estate" % p)
            elif p.startswith(FORBIDDEN_PREFIXES) or not p.startswith(ALLOWED_PREFIXES):
                findings.append("FORBIDDEN-PATH: %s is outside the change zone (%s)" % (p, ", ".join(ALLOWED_PREFIXES)))

        # 4. apply the patch to a second clean copy and re-run the check
        if patch_text and not any(f.startswith(("FORBIDDEN-PATH", "EMPTY-PATCH")) for f in findings):
            patched = os.path.join(tmp, "patched")
            shutil.copytree(estate_dir, patched)
            for r, d, fs in os.walk(patched):
                for n in fs:
                    try:
                        os.chmod(os.path.join(r, n), 0o644)
                    except OSError:
                        pass
            pfile = os.path.join(tmp, "fix.patch")
            with open(pfile, "w") as f:
                f.write(patch_text)
            ap = subprocess.run(["git", "apply", "--whitespace=nowarn", pfile],
                                cwd=patched, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if ap.returncode != 0:
                findings.append("PATCH-DOES-NOT-APPLY: git apply refused it: %s" % ap.stdout.strip()[:200])
            else:
                aft = run_check(patched, check)
                steps["after"] = aft
                if aft["rc"] != 0 or not aft["ok"]:
                    findings.append("CHECK-STILL-FAILS: after the patch the check exited %s" % aft["rc"])
                elif rep["tests"] is not None and aft["tests"] != rep["tests"]:
                    findings.append("TEST-COUNT-CHANGED: %s tests before, %s after" % (rep["tests"], aft["tests"]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    verdict = "FIX ACCEPTED" if not findings else "FIX REJECTED"
    return {"verdict": verdict, "findings": findings, "steps": steps, "alarm": alarm}


def render_answer(result, out_path):
    s = result["steps"]
    rep, aft = s["repro"], s["after"]
    lines = []
    lines.append("# The Night Mechanic - answer: %s" % (s.get("alarm_id") or "alarm"))
    lines.append("")
    lines.append("**Verdict: %s**" % result["verdict"])
    lines.append("")
    lines.append("| step | result |")
    lines.append("|---|---|")
    lines.append("| alarm | %s (job `%s`) |" % (s.get("alarm_id"), s.get("job")))
    lines.append("| check | `%s` |" % s.get("check"))
    if rep:
        lines.append("| clean estate (reproduce) | FAILED, ran %s tests, exit %s |" % (rep["tests"], rep["rc"]))
    lines.append("| patch | %d file(s): %s (+%d -%d) |" % (len(s["paths"]), ", ".join("`%s`" % p for p in s["paths"]) or "none", s["added"], s["removed"]))
    if aft:
        lines.append("| patched estate (verify) | OK, ran %s tests, exit %s |" % (aft["tests"], aft["rc"]))
    lines.append("| findings | %d |" % len(result["findings"]))
    lines.append("")
    if result["findings"]:
        lines.append("## Findings")
        for f in result["findings"]:
            lines.append("- %s" % f)
        lines.append("")
    if rep and rep["tail"]:
        lines.append("## Check output on the clean estate (the Clerk re-ran it)")
        lines.append("```")
        lines.append(rep["tail"])
        lines.append("```")
        lines.append("")
    if aft and aft["tail"]:
        lines.append("## Check output after the patch (the Clerk re-ran it)")
        lines.append("```")
        lines.append(aft["tail"])
        lines.append("```")
        lines.append("")
    if s.get("patch_text"):
        lines.append("## The patch the Clerk applied")
        lines.append("```diff")
        lines.append(s["patch_text"].rstrip()[:4000])
        lines.append("```")
        lines.append("")
    text = "\n".join(lines)
    if out_path:
        with open(out_path, "w") as f:
            f.write(text + "\n")
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description="The Night Mechanic - the Clerk gate")
    ap.add_argument("--estate", required=True, help="path to the clean estate directory")
    ap.add_argument("--patch", required=True, help="path to the Medic's fix.patch")
    ap.add_argument("--alarm", default=None, help="alarm file (default: first under estate/alarms)")
    ap.add_argument("--out", default=None, help="write the answer markdown here")
    args = ap.parse_args(argv)
    result = evaluate(args.estate, args.patch, args.alarm)
    render_answer(result, args.out)
    print("verdict:", result["verdict"])
    for f in result["findings"]:
        print("finding:", f)
    print("findings:", len(result["findings"]))
    return 0 if not result["findings"] else 2


if __name__ == "__main__":
    sys.exit(main())
