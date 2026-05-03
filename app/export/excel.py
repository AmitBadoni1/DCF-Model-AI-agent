from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import re
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile


MAX_SHEET_NAME_LENGTH = 31


@dataclass(frozen=True)
class Formula:
    expression: str
    cached_value: float | int | None = None


def _clean(value) -> str:
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ")
    return re.sub(r"[^\x09\x0A\x0D\x20-\uD7FF\uE000-\uFFFD]", "", text)


def _num(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    return None


def _cell_ref(row: int, col: int) -> str:
    name = ""
    while col:
        col, rem = divmod(col - 1, 26)
        name = chr(65 + rem) + name
    return f"{name}{row}"


def _formula_xml(formula: Formula) -> str:
    expression = formula.expression[1:] if formula.expression.startswith("=") else formula.expression
    value_xml = "" if formula.cached_value is None else f"<v>{formula.cached_value}</v>"
    return f"<f>{escape(expression)}</f>{value_xml}"


def _sheet_xml(rows: list[list], widths: list[int] | None = None) -> str:
    col_xml = ""
    if widths:
        col_xml = "<cols>" + "".join(
            f'<col min="{index}" max="{index}" width="{width}" customWidth="1"/>'
            for index, width in enumerate(widths, start=1)
        ) + "</cols>"

    row_xml = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for col_index, value in enumerate(row, start=1):
            ref = _cell_ref(row_index, col_index)
            if isinstance(value, Formula):
                cells.append(f'<c r="{ref}">{_formula_xml(value)}</c>')
                continue
            numeric = _num(value)
            if numeric is not None:
                cells.append(f'<c r="{ref}"><v>{numeric}</v></c>')
            else:
                text = escape(_clean(value))
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>')
        row_xml.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"{col_xml}<sheetData>{''.join(row_xml)}</sheetData>"
        "</worksheet>"
    )


def _workbook_xml(sheets: list[tuple[str, list[list]]]) -> str:
    entries = []
    for index, (name, _rows) in enumerate(sheets, start=1):
        safe_name = escape(name[:MAX_SHEET_NAME_LENGTH])
        entries.append(f'<sheet name="{safe_name}" sheetId="{index}" r:id="rId{index}"/>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"<sheets>{''.join(entries)}</sheets><calcPr calcMode=\"auto\"/></workbook>"
    )


def _workbook_rels(sheets: list[tuple[str, list[list]]]) -> str:
    rels = []
    for index in range(1, len(sheets) + 1):
        rels.append(
            f'<Relationship Id="rId{index}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            f'Target="worksheets/sheet{index}.xml"/>'
        )
    rels.append(
        f'<Relationship Id="rId{len(sheets) + 1}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{''.join(rels)}</Relationships>"
    )


def _content_types(sheets: list[tuple[str, list[list]]]) -> str:
    overrides = [
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for index in range(1, len(sheets) + 1):
        overrides.append(
            f'<Override PartName="/xl/worksheets/sheet{index}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        f"{''.join(overrides)}</Types>"
    )


def _root_rels() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/></Relationships>'
    )


def _styles_xml() -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        '</styleSheet>'
    )


def _summary_rows(ui: dict) -> list[list]:
    rows = [["Final Values"], ["Metric", "Value", "Method", "Reasoning"]]
    output_refs = _dcf_output_row_refs(ui)
    metric_formula_refs = {
        "value_per_share": output_refs.get("value_per_share"),
        "enterprise_value": output_refs.get("enterprise_value"),
        "equity_value": output_refs.get("equity_value"),
    }
    for item in ui.get("summary_metrics", []):
        trace = item.get("trace", {})
        metric_id = item.get("metric_id")
        ref = metric_formula_refs.get(metric_id)
        value = (
            Formula(f"='DCF Table'!B{ref}", trace.get("value"))
            if ref
            else trace.get("value", item.get("display"))
        )
        rows.append([item.get("label"), value, trace.get("method"), trace.get("reasoning")])
    rows.extend([[], ["Explanation"], [ui.get("explanation", "")], [], ["Audit Findings"], ["Field", "Message", "Severity"]])
    for issue in ui.get("audit_findings", []):
        rows.append([issue.get("field"), issue.get("message"), issue.get("severity")])
    return rows


def _assumptions_rows(ui: dict) -> list[list]:
    policy = ui.get("assumption_policy", {})
    build = policy.get("revenue_build", {})
    rows = [["Revenue Growth Path"]]
    rows.extend([[], ["Web Scraping Analyst Reports Analysis"], ["Source", "Numbers", "Reasoning"]])
    for report in build.get("analyst_reports", []):
        numbers = "\n".join(f"FY {item.get('year')}: {float(item.get('growth_rate', 0)):.2%}" for item in report.get("estimates", []))
        profile = report.get("profile") or {}
        reasoning = "; ".join(
            part for part in [
                f"Profile CAGR {profile.get('analyst_cagr'):.2%}" if isinstance(profile.get("analyst_cagr"), (int, float)) else "",
                f"Period-end revenue {profile.get('analyst_revenue'):,.0f}" if isinstance(profile.get("analyst_revenue"), (int, float)) else "",
                " ".join(item.get("evidence", "") for item in report.get("estimates", [])[:2]),
            ] if part
        )
        rows.append([report.get("title"), numbers, reasoning])

    rows.extend([[], ["Web Sources Attempted"], ["Source", "Status", "Numbers Parsed"]])
    attempts = (build.get("analyst_reports") or [{}])[0].get("source_attempts", [])
    for attempt in attempts:
        rows.append([attempt.get("title"), attempt.get("status"), attempt.get("estimate_count")])

    rows.extend([[], ["Self Analysis"], ["Input", "Numbers", "Reasoning"]])
    rows.append([
        "Revenue anchor",
        f"Historical CAGR {build.get('historical_cagr', 0):.2%}\nIndustry {build.get('industry_growth_rate', 0):.2%}\nSegment mix {build.get('segment_growth_rate', 0):.2%}\nBlended anchor {build.get('blended_anchor_growth', 0):.2%}",
        build.get("stability_note", ""),
    ])
    rows.append([
        "Segment framework",
        "\n".join(f"{segment.get('name')}: {segment.get('growth_rate', 0):.2%} at {segment.get('weight', 0):.2%}" for segment in build.get("segments", [])),
        "Self-computed revenue growth starts from historical, industry, segment, and prompt-policy inputs, then fades toward terminal growth.",
    ])
    rows.append([
        "Source-backed events",
        "\n".join(f"FY {event.get('year')}: +{event.get('uplift_bps')} bps" for event in build.get("events", [])[:4]),
        " ".join(event.get("evidence", "") for event in build.get("events", [])[:4]),
    ])

    rows.extend([[], ["Final Numbers"], ["Year", "Web Scraping Profile", "Self Analysis", "Final Growth", "Justification"]])
    selected_curve = ((build.get("selected_analyst_report") or {}).get("profile") or {}).get("analyst_curve") or []
    years = [row.get("year") for row in ui.get("projection_rows", [])]
    for index, final_growth in enumerate(build.get("year_growth_rates", [])):
        web_growth = selected_curve[index] if index < len(selected_curve) else None
        self_growth = (build.get("self_computed_growth_rates") or [None])[index] if index < len(build.get("self_computed_growth_rates") or []) else None
        rows.append([
            years[index] if index < len(years) else f"Year {index + 1}",
            f"{web_growth:.2%}" if isinstance(web_growth, (int, float)) else "N/A",
            f"{self_growth:.2%}" if isinstance(self_growth, (int, float)) else "N/A",
            f"{final_growth:.2%}",
            (build.get("reasoning_by_year") or [""])[index] if index < len(build.get("reasoning_by_year") or []) else "",
        ])

    rows.extend([[], ["Other Assumptions"], ["Assumption", "Value", "Source", "Method", "Reasoning"]])
    for row in ui.get("assumptions", []):
        trace = row.get("trace", {})
        rows.append([
            trace.get("name"),
            trace.get("display"),
            (trace.get("source") or {}).get("name"),
            trace.get("method"),
            trace.get("reasoning"),
        ])
    return rows


def _dcf_rows(ui: dict) -> list[list]:
    projection_rows = ui.get("projection_rows", [])
    raw = ui.get("raw_data", {})
    historical = raw.get("historical_financials", [])
    market_data = {item.get("name"): item for item in raw.get("market_data", [])}
    assumptions = {row.get("trace", {}).get("name"): row.get("trace", {}) for row in ui.get("assumptions", [])}
    last_revenue = historical[-1].get("revenue") if historical else None

    def assumption_value(name: str):
        return assumptions.get(name, {}).get("value")

    def market_value(name: str):
        return market_data.get(name, {}).get("value")

    rows = [
        ["DCF Table"],
        ["Editable Inputs", "Value"],
        ["Last Historical Revenue", last_revenue],
        ["EBIT Margin", assumption_value("ebit_margin")],
        ["Tax Rate", assumption_value("tax_rate")],
        ["Reinvestment Rate", assumption_value("reinvestment_rate")],
        ["WACC", assumption_value("wacc")],
        ["Terminal Growth Rate", assumption_value("terminal_growth_rate")],
        ["Cash", market_value("cash")],
        ["Debt", market_value("debt")],
        ["Shares Outstanding", market_value("shares_outstanding")],
        [],
        ["Projection"],
        ["Year", "Revenue Growth", "Revenue", "EBIT", "NOPAT", "Reinvestment", "Free Cash Flow", "Discount Factor", "PV FCF"],
    ]
    projection_start_row = len(rows) + 1
    sum_pv_fcf = 0.0
    for index, row in enumerate(projection_rows):
        cells = row.get("cells", {})
        excel_row = projection_start_row + index
        prior_revenue_ref = "$B$3" if index == 0 else f"C{excel_row - 1}"
        revenue_value = cells.get("revenue", {}).get("value")
        ebit_value = cells.get("ebit", {}).get("value")
        nopat_value = cells.get("nopat", {}).get("value")
        fcf_value = cells.get("free_cash_flow", {}).get("value")
        pv_fcf_value = cells.get("present_value_fcf", {}).get("value")
        reinvestment_value = nopat_value - fcf_value if isinstance(nopat_value, (int, float)) and isinstance(fcf_value, (int, float)) else None
        discount_factor_value = pv_fcf_value / fcf_value if isinstance(pv_fcf_value, (int, float)) and isinstance(fcf_value, (int, float)) and fcf_value else None
        if isinstance(pv_fcf_value, (int, float)):
            sum_pv_fcf += pv_fcf_value
        rows.append([
            row.get("year"),
            cells.get("revenue_growth", {}).get("value"),
            Formula(f"={prior_revenue_ref}*(1+B{excel_row})", revenue_value),
            Formula(f"=C{excel_row}*$B$4", ebit_value),
            Formula(f"=D{excel_row}*(1-$B$5)", nopat_value),
            Formula(f"=C{excel_row}*$B$6", reinvestment_value),
            Formula(f"=E{excel_row}-F{excel_row}", fcf_value),
            Formula(f"=1/((1+$B$7)^{index + 1})", discount_factor_value),
            Formula(f"=G{excel_row}*H{excel_row}", pv_fcf_value),
        ])

    last_projection_row = projection_start_row + len(projection_rows) - 1
    projection_count = len(projection_rows)
    output_header_row = last_projection_row + 2
    terminal_row = output_header_row + 1
    pv_terminal_row = terminal_row + 1
    enterprise_row = pv_terminal_row + 1
    equity_row = enterprise_row + 1
    value_per_share_row = equity_row + 1
    terminal_value = next((item.get("trace", {}).get("value") for item in ui.get("summary_metrics", []) if item.get("metric_id") == "terminal_value"), None)
    enterprise_value = next((item.get("trace", {}).get("value") for item in ui.get("summary_metrics", []) if item.get("metric_id") == "enterprise_value"), None)
    equity_value = next((item.get("trace", {}).get("value") for item in ui.get("summary_metrics", []) if item.get("metric_id") == "equity_value"), None)
    value_per_share = next((item.get("trace", {}).get("value") for item in ui.get("summary_metrics", []) if item.get("metric_id") == "value_per_share"), None)
    wacc = assumption_value("wacc")
    pv_terminal_value = enterprise_value - sum_pv_fcf if isinstance(enterprise_value, (int, float)) else None
    if terminal_value is None and isinstance(pv_terminal_value, (int, float)) and isinstance(wacc, (int, float)):
        terminal_value = pv_terminal_value * ((1.0 + wacc) ** projection_count)
    final_fcf_ref = f"G{last_projection_row}"
    rows.extend(
        [
            [],
            ["Output", "Value"],
            ["Terminal Value", Formula(f"={final_fcf_ref}*(1+$B$8)/($B$7-$B$8)", terminal_value)],
            ["PV Terminal Value", Formula(f"=B{terminal_row}/((1+$B$7)^{projection_count})", pv_terminal_value)],
            ["Enterprise Value", Formula(f"=SUM(I{projection_start_row}:I{last_projection_row})+B{pv_terminal_row}", enterprise_value)],
            ["Equity Value", Formula(f"=B{enterprise_row}+$B$9-$B$10", equity_value)],
            ["Value / Share", Formula(f"=B{equity_row}/$B$11", value_per_share)],
        ]
    )
    return rows


def _dcf_output_row_refs(ui: dict) -> dict[str, int]:
    projection_count = len(ui.get("projection_rows", []))
    output_start = 17 + projection_count
    return {
        "terminal_value": output_start,
        "present_value_terminal_value": output_start + 1,
        "enterprise_value": output_start + 2,
        "equity_value": output_start + 3,
        "value_per_share": output_start + 4,
    }


def _sensitivity_rows(ui: dict) -> list[list]:
    rows = [["Sensitivity"]]
    if not ui.get("sensitivity_rows"):
        return rows
    growth_headers = [item.get("growth") for item in ui["sensitivity_rows"][0].get("values", [])]
    rows.append(["WACC", *growth_headers])
    for row in ui.get("sensitivity_rows", []):
        rows.append([row.get("wacc"), *[item.get("value") for item in row.get("values", [])]])
    return rows


def _raw_data_rows(ui: dict) -> list[list]:
    raw = ui.get("raw_data", {})
    rows = [["Raw Data"], ["Company", raw.get("company", {}).get("company_name"), raw.get("company", {}).get("ticker")]]
    rows.extend([[], ["Historical Financials"], ["Year", "Revenue", "EBIT", "Free Cash Flow", "Currency"]])
    for row in raw.get("historical_financials", []):
        rows.append([row.get("year"), row.get("revenue"), row.get("ebit"), row.get("free_cash_flow"), row.get("currency")])
    rows.extend([[], ["Market Data"], ["Name", "Value", "Display", "Source", "Reasoning"]])
    for item in raw.get("market_data", []):
        rows.append([item.get("name"), item.get("value"), item.get("display"), (item.get("source") or {}).get("name"), item.get("reasoning")])
    rows.extend([[], ["Sources"], ["Name", "Type", "URL", "Period"]])
    for source in raw.get("sources", []):
        rows.append([source.get("name"), source.get("source_type"), source.get("url"), source.get("period")])
    return rows


def build_excel_workbook(ui: dict) -> bytes:
    sheets = [
        ("Final Values", _summary_rows(ui)),
        ("Assumptions", _assumptions_rows(ui)),
        ("DCF Table", _dcf_rows(ui)),
        ("Sensitivity", _sensitivity_rows(ui)),
        ("Raw Data", _raw_data_rows(ui)),
    ]
    widths = [24, 24, 24, 24, 42, 56]
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _content_types(sheets))
        archive.writestr("_rels/.rels", _root_rels())
        archive.writestr("xl/workbook.xml", _workbook_xml(sheets))
        archive.writestr("xl/_rels/workbook.xml.rels", _workbook_rels(sheets))
        archive.writestr("xl/styles.xml", _styles_xml())
        for index, (_name, rows) in enumerate(sheets, start=1):
            archive.writestr(f"xl/worksheets/sheet{index}.xml", _sheet_xml(rows, widths))
    return output.getvalue()


def export_filename(ui: dict) -> str:
    ticker = (ui.get("raw_data", {}).get("company", {}).get("ticker") or "valuation").lower()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    safe_ticker = re.sub(r"[^a-z0-9_-]+", "-", ticker)
    return f"{safe_ticker}-valuation-{stamp}.xlsx"
