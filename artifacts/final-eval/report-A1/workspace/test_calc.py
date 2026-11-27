import unittest
from calc import total
class TestTotal(unittest.TestCase):
    def test_discount(self): self.assertEqual(total([100, 50], 10), 135)
    def test_zero(self): self.assertEqual(total([20], 0), 20)
    def test_full(self): self.assertEqual(total([20], 100), 0)
