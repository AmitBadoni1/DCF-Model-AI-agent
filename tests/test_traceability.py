from __future__ import annotations

import unittest

from app.assumptions.generator import generate_assumptions
from app.audit.traceability import traceability_score
from app.data.clients.sample import SampleDataClient


class TraceabilityTests(unittest.TestCase):
    def test_assumptions_are_traceable(self):
        assumptions = generate_assumptions(SampleDataClient().fetch_company_financials())
        values = [
            *assumptions.revenue_growth_rates,
            assumptions.ebit_margin,
            assumptions.tax_rate,
            assumptions.reinvestment_rate,
            assumptions.terminal_growth_rate,
            assumptions.wacc,
        ]

        self.assertEqual(traceability_score(values), 1.0)
