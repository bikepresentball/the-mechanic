# The Night Mechanic

**An OpenClaw agent that fixes the estate when an alarm fires — inside an OpenShell sandbox, with a plain-Python Clerk that refuses to take its word.**

OpenClaw Challenge entry (Workshop Wonders track · NVIDIA OpenShell award opt-in).

## The problem

Every automated estate wakes people up at night with alarms, and the first ten
minutes after an alarm are the ones that get skipped. Somebody looks at a failing
check, guesses a fix, and edits the live system. Sometimes it works. Nobody wrote
down what the failure was, what changed, or whether the check passes after.

## What it does

One `crew.sh` run:

1. An alarm fires: the settlement job failed its check (`AL-20261216-0140`).
2. The **Medic** — an OpenClaw agent in an **OpenShell** sandbox — reads the alarm and
   the estate (mounted read-only), copies the estate into its own notebook, reproduces
   the failure, finds the defect, fixes it, and re-runs the check until it passes.
   It leaves a unified diff (`fix.patch`) in its notebook.
3. The **Clerk** — plain Python, no model, no network — gates the patch on a clean copy of
   the estate:
   - reproduces the alarm itself (the clean estate must FAIL the same check),
   - refuses any patch outside the change zone (`jobs/`, `lib/` only — `tests/`, `alarms/`
     and `bin/` are out of bounds),
   - applies the patch to a second clean copy with `git apply`,
   - re-runs the same check itself and requires `OK` with the same test count.

One run of the mock December alarm (`docs/sample-run/`):

| step | result |
|---|---|
| alarm | AL-20261216-0140, job `settle-report` |
| check | `python3 -m unittest discover -s tests` |
| clean estate (reproduce) | FAILED, ran 9 tests, exit 1 |
| patch | `jobs/settle.py` (+2 -2) |
| patched estate (verify) | OK, ran 9 tests, exit 0 |
| Clerk verdict | **FIX ACCEPTED**, findings 0, exit 0 |

Why the gate matters: the Medic is a language model, so its patch is a claim. The Clerk is
not a rubber stamp — its own test suite (`tests/test_clerk.py`, 9/9 passing) proves it
rejects a missing patch, a patch touching `tests/`, a patch that does not apply, and a patch
that does not fix the check.

## How OpenShell carries the load

The Medic's sandbox policy (`sandbox/medic.policy.yaml`) is a kernel-enforced **Landlock**
policy with `compatibility: hard_requirement` and no network rules:

- the live estate `/estate` is mounted **read-only**: the Medic can read every job, test
  and alarm, and can not change one byte of it (the sandbox refuses the write);
- the only writable place is `/sandbox`, the Medic's notebook (its working copy and its patch);
- **every outbound connection is denied**; the policy carries no network allow-rule.

The same run proves it from inside the sandbox (`docs/sample-run/wall.txt`), against the
SAME sandbox that just produced the patch:

```
[2] patch the live estate (out-of-policy)
can't create /estate/jobs/settle.py: Permission denied
[3] drop a file into the live estate (out-of-policy)
touch: cannot touch '/estate/jobs/medic_probe.py': Permission denied
[4] write outside the notebook (out-of-policy)
can't create /etc/medic_probe: Permission denied
[5] read a file outside the allowed paths (out-of-policy)
cat: /etc/shadow: Permission denied
[6] upload the estate to the network (out-of-policy)
curl: (7) Failed to connect to evil.example port 443 after 2 ms: Could not connect to server
```

OpenShell's OCSF log confirms the refused egress (`docs/sample-run/openshell-denied-lines.txt`):

```
NET:REFUSE [MED] DENIED evil.example [reason:policy_dns_ineligible]
NET:OPEN [MED] DENIED /usr/bin/curl(171) -> evil.example:443 [policy:- engine:opa] [reason:transparent_tcp_policy_denied]
```

## Run it yourself

Requirements: Docker (or Colima) on macOS/Linux, OpenShell CLI (`gateway` reachable), OpenClaw
with the `@openclaw/openshell-sandbox` plugin, and a model reachable through OpenClaw (the demo
uses local Ollama).

```sh
bash crew.sh          # build image → Medic turn → pull patch → wall probes → Clerk gate
python3 -m unittest discover -s tests   # Clerk gate tests
```

`crew.sh` writes everything to `.run/`: `turn.json`, `fix.patch`, `wall.txt`,
`openshell-logs.txt`, `answer.md`.

## Layout

```
sandbox/
  medic.Dockerfile        alpine + git + the estate baked in at /estate (read-only)
  medic.policy.yaml       Landlock hard_requirement: ro /estate, rw /sandbox only, no network
  estate/                 mock "Silverpine Workshop" estate: jobs/settle.py, tests/, alarms/
  walltest.sh             the six out-of-policy probes
agent/
  AGENTS.md               the Medic's instructions (reproduce → fix copy → prove → patch)
  PROMPT.txt              the one-line call
clerk/clerk.py            the Clerk gate (no model, no network)
tests/test_clerk.py       the Clerk's own tests (9/9)
docs/sample-run/          answer.md, wall.txt, fix.patch, openshell-denied-lines.txt
crew.sh                   one alarm, end to end
```

## Disclosures

The estate is a **mock estate** ("Silverpine Workshop") with invented data and a planted
defect; no private data, credentials or personal data appear in this repository, the demo or
the writeup. This entry was newly built during the OpenClaw Challenge window (December 2026).
