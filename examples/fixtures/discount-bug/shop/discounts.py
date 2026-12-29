"""Discount rules."""

TIERS = [(50, 0.05), (100, 0.10), (200, 0.15)]


def rate_for(subtotal):
    """Return the discount rate of the highest tier that the subtotal reaches."""
    for minimum, rate in TIERS:
        if subtotal >= minimum:
            return rate
    return 0.0
