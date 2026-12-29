import unittest

from shop.cart import total


class CartTest(unittest.TestCase):
    def test_empty_cart_is_free(self):
        self.assertEqual(total([]), 0)

    def test_small_order_pays_shipping(self):
        self.assertEqual(total([(10, 2)]), 24.99)

    def test_first_tier(self):
        self.assertEqual(total([(80, 1)]), 76.0)

    def test_second_tier(self):
        self.assertEqual(total([(50, 2)]), 90.0)

    def test_top_tier(self):
        self.assertEqual(total([(100, 3)]), 255.0)


if __name__ == "__main__":
    unittest.main()
