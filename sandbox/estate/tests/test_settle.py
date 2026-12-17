import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "jobs"))
from settle import FEE_CAP, service_fee, ticket_total


class SettleTests(unittest.TestCase):
    def test_fee_basic(self):
        self.assertEqual(service_fee("100.00"), Decimal("7.50"))

    def test_fee_cap(self):
        self.assertEqual(service_fee("1000.00"), FEE_CAP)

    def test_fee_at_boundary(self):
        self.assertEqual(service_fee("320.00"), Decimal("24.00"))

    def test_fee_above_boundary(self):
        self.assertEqual(service_fee("321.00"), Decimal("24.00"))

    def test_fee_rounds_half_up(self):
        # 0.20 * 7.5% = 0.015 -> rounds half up to 0.02
        self.assertEqual(service_fee("0.20"), Decimal("0.02"))

    def test_fee_exact_cent(self):
        self.assertEqual(service_fee("10.00"), Decimal("0.75"))

    def test_fee_tiny_rounds_to_zero(self):
        # 0.06 * 7.5% = 0.0045 -> rounds down to 0.00
        self.assertEqual(service_fee("0.06"), Decimal("0.00"))

    def test_fee_zero(self):
        self.assertEqual(service_fee("0.00"), Decimal("0.00"))

    def test_ticket_total(self):
        self.assertEqual(ticket_total("100.00"), Decimal("107.50"))


if __name__ == "__main__":
    unittest.main()
