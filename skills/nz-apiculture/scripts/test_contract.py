#!/usr/bin/env python3
"""Offline workbook and publication checks."""
from datetime import datetime
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
INDEX = ('<html><a href="/dmsdocument/70858-2025-Apiculture-monitoring-data" data-size="SIZE">'
         '<span>2025 Apiculture monitoring data [XLSX, 73 KB]</span></a></html>')


def workbook(number, changes):
    cells = SAMPLE[str(number)].copy()
    if number == 5:
        for i, name in zip([*range(7, 17), *range(18, 25), 26], cli.REGIONS):
            cells[f"B{i}"] = name
            if i != 20:
                for col in "GLQ":
                    cells[f"{col}{i}"] = str({16: 9, 24: 5 + int(cells[col + "20"]),
                                              26: 14 + int(cells[col + "20"])}.get(i, 1))
    cells.update(changes or {})
    strings, sheet = ET.Element("sst"), ET.Element("sheetData")
    for pos, value in cells.items():
        cell = ET.SubElement(sheet, "c", r=pos)
        if not value.isdigit():
            cell.set("t", "s")
            ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
            value = str(len(strings) - 1)
        ET.SubElement(cell, "v").text = value
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
        archive.writestr(f"xl/worksheets/sheet{number}.xml", ET.tostring(sheet))
    return out.getvalue()


class Checks(unittest.TestCase):
    def ask(self, command, *args, changes=None, page=INDEX, code=0, now=datetime(2026, 12, 23), blob=None):
        data = workbook(cli.TABLES[command][0], changes) if blob is None else blob
        if isinstance(page, str):
            page = page.replace("SIZE", str(len(data)))
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(data, None, None)):
            clock.now.return_value = now
            result = cli.read([command, *args, "--json"])
        self.assertTrue(result["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(result.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(result["results"], [])
        return result

    def test_tables(self):
        data = self.ask("registrations", "--region", "canterbury")
        self.assertEqual(data["meta"]["total"], 18)
        self.assertEqual(data["results"], [dict(region="Canterbury", enterprises=1094, apiaries=7483, hives=75994)])
        self.assertEqual(self.ask("crop")["results"][-1], dict(area="New Zealand", estimated_tonnes=15500,
                                                              kg_per_hive=30.9))
        prices = self.ask("prices")
        self.assertEqual(prices["meta"]["latest_data"], "2025-06-30")
        self.assertEqual(prices["results"][-1]["range_nzd_per_kg_ex_gst"], "7.00-180.00")

    def test_bad_values(self):
        for key in ("Q5", "G7", "L20", "Q26", "B30"):
            self.ask("registrations", changes={key: "0"}, code=6)
        for key, value in [("N11", "15501"), ("N4", "2024 (tonnes)"), ("N9", "…")]:
            self.ask("crop", changes={key: value}, code=6)
        for key, value in [("B25", "GST included"), ("O6", "…"), ("C9", "Unknown"), ("O9", "200.00-2.00")]:
            self.ask("prices", changes={key: value}, code=6)

    def test_publication(self):
        for page in ("", INDEX[:-12], INDEX.replace("<html>", '<a rel="next">'), INDEX.replace("SIZE", "3"),
                     INDEX.replace("</html>", "2026 Apiculture monitoring data</html>")):
            self.ask("crop", page=page, code=6)
        self.ask("crop", blob=b"broken", code=6)
        self.ask("crop", now=datetime(2027, 4, 1), code=6)
        self.ask("prices", now=datetime(2025, 6, 1), code=6)

    def test_errors(self):
        self.ask("registrations", "--region", "nonsense", code=2)
        self.ask("crop", "--region", "Canterbury", code=2)
        self.ask("prices", page=cli.nzfetch.Blocked("wall"), code=4)
        self.ask("prices", page=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask("prices", page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("apiculture tests failed")
    report["checks"].append("apiculture fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
