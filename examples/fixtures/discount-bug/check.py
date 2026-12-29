"""Independent check, so that editing the tests does not count as a fix."""
from shop.cart import total

assert total([]) == 0
assert total([(10, 2)]) == 24.99
assert total([(80, 1)]) == 76.0
assert total([(50, 2)]) == 90.0
assert total([(100, 3)]) == 255.0
