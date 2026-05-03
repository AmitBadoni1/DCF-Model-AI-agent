from __future__ import annotations

import unittest

from app.assumptions.generator import generate_assumptions
from app.data.clients.sample import SampleDataClient
from app.valuation.dcf import run_dcf


class DcfTests(unittest.TestCase):
    def test_run_dcf_produces_positive_value_per_share(self):
        financials = SampleDataClient().fetch_company_financials()
        assumptions = generate_assumptions(financials)
        result = run_dcf(financials, assumptions)

        self.assertGreater(result.value_per_share.value, 0)
        self.assertEqual(len(result.projection_table), 5)
        self.assertEqual(result.audit_report.traceability_score, 1.0)
