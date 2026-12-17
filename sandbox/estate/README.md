# Silverpine Workshop - estate copy

A miniature automation estate, stored as the evidence for a fired alarm.

- `alarms/` - fired alarms. Each alarm names the job, the check command and the failing output.
- `jobs/` - the scripts the alarms watch. `jobs/settle.py` is the settlement math for repair tickets.
- `tests/` - the tests. The check for this estate is `python3 -m unittest discover -s tests`, run from the estate root.

This is a mock estate with invented data.
