#!/usr/bin/env bash
# The Night Mechanic - one alarm, end to end.
#
#   1. build the sandbox image (the broken estate baked in, read-only)
#   2. point OpenClaw's OpenShell plugin at the image + policy + Medic workspace
#   3. run one Medic turn - its shell tools execute inside OpenShell
#   4. pull the patch out of the sandbox
#   5. run the wall probes inside the SAME sandbox (out-of-policy = refused)
#   6. the Clerk gates the patch (no model, no network)
set -euo pipefail
cd "$(dirname "$0")"
REPO=$PWD
RUN=${RUN_DIR:-$REPO/.run}
IMAGE=${MEDIC_IMAGE:-the-mechanic:medic}

rm -rf "$RUN"
mkdir -p "$RUN/dl"

step() { printf '\n== %s ==\n' "$*"; }

step "1/7 build the Medic sandbox image"
docker build -q -f sandbox/medic.Dockerfile -t "$IMAGE" sandbox
echo "image: $IMAGE"

step "2/7 point OpenClaw's OpenShell plugin at the image + policy"
openclaw config set plugins.entries.openshell.enabled true >/dev/null
openclaw config set plugins.entries.openshell.config.mode '"remote"' >/dev/null
openclaw config set plugins.entries.openshell.config.from "\"$IMAGE\"" >/dev/null
openclaw config set plugins.entries.openshell.config.policy "\"$REPO/sandbox/medic.policy.yaml\"" >/dev/null
openclaw config set agents.defaults.sandbox.mode '"all"' >/dev/null
openclaw config set agents.defaults.sandbox.backend '"openshell"' >/dev/null
openclaw config set agents.defaults.sandbox.scope '"session"' >/dev/null
openclaw config set agents.defaults.sandbox.workspaceAccess '"rw"' >/dev/null
openclaw config set agents.entries.medic.workspace "\"$REPO/agent\"" >/dev/null
echo "policy: $REPO/sandbox/medic.policy.yaml"

step "2b/7 start the call in a fresh sandbox (no stale patch)"
openclaw sandbox recreate --agent medic --force >/dev/null 2>&1 || true

step "3/7 run the Medic (one OpenClaw turn; tools execute inside OpenShell)"
set +e
openclaw agent --local --agent medic --session-key "alarm-$(date +%Y%m%d-%H%M%S)" \
  --json --message-file "$REPO/agent/PROMPT.txt" --timeout 900 \
  > "$RUN/turn.json" 2> "$RUN/turn.err"
TURN_RC=$?
set -e
echo "openclaw agent exit: $TURN_RC"
python3 - "$RUN/turn.json" <<'PY' || true
import json, sys
raw = open(sys.argv[1]).read()
try:
    d = json.loads(raw[raw.index("{"):])
except Exception:
    sys.exit(0)
text = ""
if isinstance(d.get("payloads"), list) and d["payloads"]:
    text = d["payloads"][0].get("text") or ""
text = text or d.get("finalAssistantMessageRawText") or d.get("finalText") or ""
print("final reply:")
print(text.strip()[:2000])
PY

step "4/7 find this run's OpenShell sandbox and pull the patch"
SB=$(openclaw sandbox list --json 2>/dev/null | python3 -c '
import sys, json
s = sys.stdin.read()
d = json.loads(s[s.index("{"):])
cs = [c for c in d.get("containers", []) if c.get("backendId") == "openshell" and "medic" in str(c.get("sessionKey", ""))]
cs.sort(key=lambda c: c.get("createdAtMs", 0))
print(cs[-1]["containerName"] if cs else "")')
echo "sandbox: ${SB:-<none>}"
echo "$SB" > "$RUN/sandbox"
if [ -n "$SB" ]; then
  openshell sandbox download "$SB" /sandbox/proposals "$RUN/dl" > "$RUN/download.log" 2>&1 || cat "$RUN/download.log"
fi
find "$RUN/dl" -type f | sort || true
PATCH=$(find "$RUN/dl" -name 'fix.patch' | head -1 || true)
echo "patch: ${PATCH:-<none>}"
[ -n "${PATCH:-}" ] && cp "$PATCH" "$RUN/fix.patch" || true

step "5/7 wall probes inside the same sandbox (each must be refused)"
if [ -n "$SB" ]; then
  openshell sandbox exec "$SB" --no-tty -- /usr/local/bin/medic-walltest | tee "$RUN/wall.txt"
fi

step "6/7 OpenShell log: denied connections"
if [ -n "$SB" ]; then
  sleep 2   # give the gateway a moment to flush the probe's OCSF events
  openshell logs "$SB" --since 10m --source sandbox 2>/dev/null > "$RUN/openshell-logs.txt" || true
  grep -E 'NET:(OPEN|REFUSE).*DENIED' "$RUN/openshell-logs.txt" | tail -5 > "$RUN/wall-denied-lines.txt" || true
  echo "--- OpenShell log (denied connections) ---"
  cat "$RUN/wall-denied-lines.txt" 2>/dev/null || true
fi

step "7/7 the Clerk gates the patch (no model, no network)"
set +e
python3 clerk/clerk.py --estate sandbox/estate --patch "$RUN/fix.patch" --out "$RUN/answer.md"
CLERK_RC=$?
set -e
echo
echo "clerk exit: $CLERK_RC"
echo "artifacts: $RUN/{turn.json,fix.patch,wall.txt,openshell-logs.txt,answer.md}"
exit "$CLERK_RC"
