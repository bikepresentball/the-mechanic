# The Night Mechanic - answer: AL-20261216-0140

**Verdict: FIX ACCEPTED**

| step | result |
|---|---|
| alarm | AL-20261216-0140 (job `settle-report`) |
| check | `python3 -m unittest discover -s tests` |
| clean estate (reproduce) | FAILED, ran 9 tests, exit 1 |
| patch | 1 file(s): `jobs/settle.py` (+2 -2) |
| patched estate (verify) | OK, ran 9 tests, exit 0 |
| findings | 0 |

## Check output on the clean estate (the Clerk re-ran it)
```
FAIL: test_fee_rounds_half_up (test_settle.SettleTests.test_fee_rounds_half_up)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/private/var/folders/y1/008qn4yx5cd59q525qfwgwjc0000gn/T/mechanic-clerk-ignvkgje/clean/tests/test_settle.py", line 25, in test_fee_rounds_half_up
    self.assertEqual(service_fee("0.20"), Decimal("0.02"))
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: Decimal('0.01') != Decimal('0.02')

----------------------------------------------------------------------
Ran 9 tests in 0.001s

FAILED (failures=1)
```

## Check output after the patch (the Clerk re-ran it)
```
.........
----------------------------------------------------------------------
Ran 9 tests in 0.000s

OK
```

## The patch the Clerk applied
```diff
diff --git a/jobs/settle.py b/jobs/settle.py
index 3af1d76..f3599ed 100644
--- a/jobs/settle.py
+++ b/jobs/settle.py
@@ -1,5 +1,5 @@
 """Settlement math for Silverpine Workshop repair tickets."""
-from decimal import Decimal, ROUND_DOWN
+from decimal import Decimal, ROUND_HALF_UP
 
 FEE_RATE = Decimal("0.075")   # 7.5% service fee
 FEE_CAP = Decimal("24.00")    # cap per ticket
@@ -12,7 +12,7 @@ def service_fee(amount):
     The vendor contract says fees round half up to the nearest cent and are
     capped at $24.00 per ticket.
     """
-    fee = (Decimal(amount) * FEE_RATE).quantize(CENT, rounding=ROUND_DOWN)
+    fee = (Decimal(amount) * FEE_RATE).quantize(CENT, rounding=ROUND_HALF_UP)
     return min(fee, FEE_CAP)
```

