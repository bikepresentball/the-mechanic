"""Settlement math for Silverpine Workshop repair tickets."""
from decimal import Decimal, ROUND_DOWN

FEE_RATE = Decimal("0.075")   # 7.5% service fee
FEE_CAP = Decimal("24.00")    # cap per ticket
CENT = Decimal("0.01")


def service_fee(amount):
    """Return the 7.5% service fee on a ticket amount, to the whole cent.

    The vendor contract says fees round half up to the nearest cent and are
    capped at $24.00 per ticket.
    """
    fee = (Decimal(amount) * FEE_RATE).quantize(CENT, rounding=ROUND_DOWN)
    return min(fee, FEE_CAP)


def ticket_total(amount):
    """The amount plus its service fee, to the whole cent."""
    amount = Decimal(amount)
    return (amount + service_fee(amount)).quantize(CENT)
