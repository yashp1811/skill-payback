"""Shopping cart totals."""
from .discounts import rate_for

FREE_SHIPPING_FROM = 75
SHIPPING_FEE = 4.99


def total(items):
    """Return what the customer pays for a list of (price, quantity) pairs."""
    subtotal = sum(price * quantity for price, quantity in items)
    discounted = subtotal * (1 - rate_for(subtotal))
    shipping = 0 if discounted >= FREE_SHIPPING_FROM or not items else SHIPPING_FEE
    return round(discounted + shipping, 2)
