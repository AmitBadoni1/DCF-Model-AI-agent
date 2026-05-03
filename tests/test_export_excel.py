from __future__ import annotations

import unittest
from zipfile import ZipFile
from io import BytesIO

from app.api.presenter import build_ui_payload
from app.export.excel import build_excel_workbook
from app.pipeline import run_valuation


class ExcelExportTests(unittest.TestCase):
    def _sheet_xml(self, workbook_bytes: bytes, sheet_index: int) -> str:
        with ZipFile(BytesIO(workbook_bytes)) as archive:
            return archive.read(f"xl/worksheets/sheet{sheet_index}.xml").decode("utf-8")

    def test_dcf_export_contains_visible_formulas(self):
        ui = build_ui_payload(run_valuation("SAMPLE"))
        workbook = build_excel_workbook(ui)
        dcf_xml = self._sheet_xml(workbook, 3)

        self.assertIn("<f>$B$3*(1+B15)</f>", dcf_xml)
        self.assertIn("<f>C15*$B$4</f>", dcf_xml)
        self.assertIn("<f>E15-F15</f>", dcf_xml)
        self.assertIn("<f>SUM(I15:I19)+B23</f>", dcf_xml)
        self.assertRegex(dcf_xml, r"<c r=\"C15\"><f>[^<]+</f><v>[^<]+</v></c>")

    def test_summary_export_links_to_dcf_outputs(self):
        ui = build_ui_payload(run_valuation("SAMPLE"))
        workbook = build_excel_workbook(ui)
        summary_xml = self._sheet_xml(workbook, 1)

        self.assertIn("<f>'DCF Table'!B26</f>", summary_xml)
        self.assertIn("<f>'DCF Table'!B24</f>", summary_xml)
        self.assertIn("<f>'DCF Table'!B25</f>", summary_xml)


if __name__ == "__main__":
    unittest.main()
