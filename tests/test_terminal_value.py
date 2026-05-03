from __future__ import annotations

import unittest

from app.core.errors import ValidationError
from app.valuation.terminal_value import gordon_growth_terminal_value


class TerminalValueTests(unittest.TestCase):
    def test_terminal_value_requires_wacc_above_growth(self):
        with self.assertRaises(ValidationError):
            gordon_growth_terminal_value(100, 0.03, 0.03)

    def test_terminal_value_calculation(self):
        self.assertEqual(round(gordon_growth_terminal_value(100, 0.08, 0.03), 2), 2060.0)

