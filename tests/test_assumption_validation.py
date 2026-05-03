from __future__ import annotations

import unittest

from app.assumptions.generator import generate_assumptions
from app.audit.validator import validate_assumptions
from app.data.clients.sample import SampleDataClient


class AssumptionValidationTests(unittest.TestCase):
    def test_sample_assumptions_validate(self):
        financials = SampleDataClient().fetch_company_financials()
        assumptions = generate_assumptions(financials)
        report = validate_assumptions(financials, assumptions)

        self.assertIn(report.status, {"passed", "passed_with_warnings"})
