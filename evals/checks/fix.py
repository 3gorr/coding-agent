import subprocess
import sys
from pathlib import Path


def check(workspace):
    ws = Path(workspace)
    if (ws / 'test_calc.py').read_text() != TEST:
        return False
    result = subprocess.run([sys.executable, '-m', 'unittest', '-v'], cwd=ws, capture_output=True, timeout=10)
    return result.returncode == 0


TEST = '''import unittest
from calc import total
class TestTotal(unittest.TestCase):
    def test_discount(self): self.assertEqual(total([100, 50], 10), 135)
    def test_zero(self): self.assertEqual(total([20], 0), 20)
    def test_full(self): self.assertEqual(total([20], 100), 0)
'''
