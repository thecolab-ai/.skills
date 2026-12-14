#!/usr/bin/env python3
"""Deterministic release/workbook fixtures plus a bounded live Stats NZ probe."""

import importlib.util
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))

from building_consents import (  # noqa: E402
    discover_latest_release_url,
    graph_records,
    parse_annual_workbook,
    parse_release,
)


def col_letter(index: int) -> str:
    n = index + 1
    out = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        out.append(chr(ord("A") + rem))
    return "".join(reversed(out))


def build_xlsx(sheets: dict[str, list[list[object]]]) -> bytes:
    """Build a minimal valid OOXML .xlsx archive using Python stdlib only."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            + "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(sheets) + 1)
            )
            + '<Override PartName="/xl/workbook.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        sheet_tags = []
        rel_tags = []
        for idx, (name, rows) in enumerate(sheets.items(), start=1):
            sheet_tags.append(f'<sheet name="{escape(name)}" sheetId="{idx}" r:id="rId{idx}"/>')
            rel_tags.append(
                f'<Relationship Id="rId{idx}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{idx}.xml"/>'
            )
            row_xml = []
            for r_num, row in enumerate(rows, start=1):
                cells = []
                for c_idx, val in enumerate(row):
                    if val is None:
                        continue
                    ref = f"{col_letter(c_idx)}{r_num}"
                    if isinstance(val, bool):
                        cells.append(f'<c r="{ref}" t="b"><v>{1 if val else 0}</v></c>')
                    elif isinstance(val, (int, float)):
                        cells.append(f'<c r="{ref}"><v>{val}</v></c>')
                    else:
                        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(val))}</t></is></c>')
                row_xml.append(f'<row r="{r_num}">{"".join(cells)}</row>')
            zf.writestr(
                f"xl/worksheets/sheet{idx}.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(row_xml)}</sheetData></worksheet>',
            )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets>{"".join(sheet_tags)}</sheets></workbook>',
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'{"".join(rel_tags)}</Relationships>',
        )
    return buf.getvalue()


stamp = "2026-07-19T00:00:00Z"
url = "https://www.stats.govt.nz/information-releases/building-consents-issued-test/"
release = parse_release((SKILL / "tests/fixtures/release.html").read_text(), url, stamp)
regions = graph_records(release, "by region")
monthly = graph_records(release, "New dwellings consented, monthly")
assert release["publication_date"] == "2026-07-02 10:45:00"
assert release["documents"][0]["url"].endswith("building-consents-issued-test.xlsx")
assert [row["value"] for row in regions if row["category"] == "Auckland"] == [13864, 16862]
assert {row["series"] for row in monthly} == {"Actual", "Seasonally adjusted"}, monthly
assert len(monthly) == 4, monthly

# Blank CSV lines and duplicate graph nodes must not crash or duplicate records.
dup_html = (
    '<div id="pageViewData" data-value=\''
    + json.dumps({
        "Title": "Building consents issued: Test",
        "DateTaxonomyTerm": {"PublicationDate": "2026-12-02 10:45:00"},
        "PageBlocks": [
            {"BlockDocuments": [{"Title": "Test", "DocumentLink": "/assets/test.xlsx"}]},
            {"GraphHeading": "New dwellings consented, monthly", "SeriesData": [
                {"Title": "Actual", "GraphCsvData": "2026-10-01,3159\n\n"},
                {"Title": "Trend", "GraphCsvData": "2026-10-01,3264\n"},
            ]},
            {"GraphHeading": "New dwellings consented, monthly", "SeriesData": [
                {"Title": "Actual", "GraphCsvData": "2026-10-01,3159\n"},
            ]},
        ],
    })
    + "'></div>"
)
dup_release = parse_release(dup_html, url, stamp)
dup_monthly = graph_records(dup_release, "New dwellings consented, monthly")
assert [(r["series"], r["period"], r["value"]) for r in dup_monthly] == [
    ("Actual", "2026-10-01", 3159),
    ("Trend", "2026-10-01", 3264),
], dup_monthly

topic_html = (
    '<div id="pageViewData" data-value=\''
    + json.dumps({
        "PageBlocks": [
            {"PageLink": "/information-releases/building-consents-issued-september-2026/"},
            {"PageLink": "/information-releases/building-consents-issued-october-2026/"},
            {"PageLink": "/information-releases/building-consents-issued-december-2025/"},
        ]
    })
    + "'></div>"
)
assert (
    discover_latest_release_url(topic_html, "https://www.stats.govt.nz/topics/building/")
    == "https://www.stats.govt.nz/information-releases/building-consents-issued-october-2026/"
)
try:
    discover_latest_release_url('<div id="pageViewData" data-value="{}"></div>', "https://www.stats.govt.nz/topics/building/")
    raise AssertionError("missing release links must fail closed")
except ValueError:
    pass

for malformed in ('<div id="pageViewData" data-value="[]"></div>', '<div id="pageViewData" data-value="{&quot;DateTaxonomyTerm&quot;: []}"></div>'):
    try:
        parse_release(malformed, url, stamp)
        raise AssertionError("non-object release metadata must fail closed")
    except ValueError:
        pass

workbook_bytes = build_xlsx({
    "Table 1": [
        ["Table 1", None, None, None, None, None],
        [None] * 6,
        ["Building consents issued", None, None, None, None, None],
        [None] * 6,
        [None, None, None, "Residential buildings", None, None],
        [None, None, None, "New dwellings", None, None],
        [None, None, None, "All dwellings", None, "Floor area"],
        [None] * 6,
        [None] * 6,
        ["Series ref: BLDM.SFTZ", None, None, "Number", None, "m2(000)"],
        [None, None, None, "1100A1A", None, "1100A3A"],
        [None] * 6,
        ["Year ended May", None, None, None, None, None],
        [2025, None, None, 37500, None, 5900],
        [2026, None, None, 39737, None, 6200],
        ["Month", None, None, None, None, None],
    ]
})
annual = parse_annual_workbook(workbook_bytes, "https://www.stats.govt.nz/test.xlsx", stamp)
assert len(annual) == 4
assert annual[-1]["measure"] == "floor_area" and annual[-1]["provenance"] == "Table 1!F15"
try:
    parse_annual_workbook(b"not a zip", "https://www.stats.govt.nz/bad.xlsx", stamp)
    raise AssertionError("malformed workbook bytes must fail closed")
except ValueError:
    pass
for bad_numeric in ("1e309", "-1e309", "NaN"):
    bad_buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(workbook_bytes), "r") as zin, zipfile.ZipFile(bad_buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            raw = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                raw = raw.replace(b"<v>37500</v>", f"<v>{bad_numeric}</v>".encode("utf-8"))
            zout.writestr(item, raw)
    try:
        leaked = parse_annual_workbook(bad_buf.getvalue(), "https://www.stats.govt.nz/overflow.xlsx", stamp)
        raise AssertionError(f"non-finite numeric cell {bad_numeric!r} must fail closed, got {leaked!r}")
    except ValueError:
        pass
print("[PASS] fixture Stats NZ release discovery, multi-series CSV and stdlib XLSX workbook provenance")
spec = importlib.util.spec_from_file_location("building_cli", SKILL / "scripts/cli.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert module.parse_date("2026-05", end=True).isoformat() == "2026-06-01"
assert module.parse_date("2026-05-31", end=True).isoformat() == "2026-06-01"
invalid = subprocess.run([sys.executable, str(SKILL / "scripts/cli.py"), "timeseries", "--from", "2026-06", "--to", "2026-05", "--json"], capture_output=True, text=True)
assert invalid.returncode == 2 and "--from must not be after --to" in invalid.stderr

for arguments, label in (
    (["latest", "--json"], "latest building-consent release"),
    (["region", "Auckland", "--limit", "2", "--json"], "regional building-consent series"),
    (["value", "--region", "New Zealand", "--limit", "2", "--json"], "national workbook value series"),
):
    run = subprocess.run(
        [sys.executable, str(SKILL / "scripts/cli.py"), *arguments],
        capture_output=True,
        text=True,
        timeout=75,
        check=False,
    )
    if run.returncode == 0:
        payload = json.loads(run.stdout)
        assert payload["data"], f"live {label} returned no data"
        if label.startswith("latest"):
            latest_item = payload["data"][0]
            series_names = {row["series"] for row in latest_item["latest_series"]}
            assert {"Actual", "Seasonally adjusted", "Trend"}.issubset(series_names), series_names
        elif label.startswith("regional"):
            assert all(row["category"] == "Auckland" for row in payload["data"])
            assert all(row["source_url"] and row["retrieved_at"] for row in payload["data"])
        else:
            assert all(row["measure"] == "value" and row["provenance"] for row in payload["data"])
        print(f"[PASS] live official Stats NZ {label}")
    elif run.returncode in {4, 5}:
        print(f"[SKIP] Stats NZ blocked/unavailable: {run.stderr.strip()}")
        break
    else:
        print(run.stderr, file=sys.stderr)
        raise SystemExit(1)
