#!/usr/bin/env python3
"""Check Stats NZ release selection and table semantics offline."""
from datetime import datetime
import io
import html
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
RELEASE = dict(Title="Agricultural production statistics: Year to June 2025",
               PageLink="/information-releases/agricultural-production-statistics-year-to-june-2025/",
               PageDate="2026-04-16 10:45:00")
BOOK = ("/assets/Uploads/Agricultural-production-statistics/Agricultural-production-statistics-Year-to-June-2025"
        "/Download-data/agricultural-production-statistics-year-to-june-2025.xlsx")


def page(**content):
    return '<div data-value="' + html.escape(json.dumps(content)) + '"></div></html>'


INDEX = page(PageLink="/publications/", Pagination=dict(currentPage=1, pageStart=0, notFirstPage=False, pageLength=2),
             PaginatedBlockPages=[RELEASE, dict(PageDate="2025-05-05 10:45:00")])
REPORT = page(**RELEASE, PageBlocks=[dict(BlockDocuments=[dict(DocumentExtension="xlsx", DocumentLink=BOOK)])])


def workbook(changes=None):
    cells = {}
    for start, columns in ((10, "CDEFGHIJKLMN"), (36, "CDEFGH")):
        for i, region in enumerate(cli.REGIONS, start):
            cells[f"A{i}"] = region
            cells.update({f"{col}{i}": "-" for col in columns})
    cells.update(DATA)
    cells.update(changes or {})
    strings, sheet = ET.Element("sst"), ET.Element("worksheet")
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as archive:
        for key, value in cells.items():
            if value is None:
                continue
            cell = ET.SubElement(sheet, "c", r=key)
            if value == "#N/A":
                cell.set("t", "e")
            elif not value.lstrip("-").replace(".", "").isdigit():
                cell.set("t", "s")
                ET.SubElement(ET.SubElement(strings, "si"), "t").text = value
                value = str(len(strings) - 1)
            ET.SubElement(cell, "v").text = value
        archive.writestr("xl/worksheets/sheet9.xml", ET.tostring(sheet))
        archive.writestr("xl/sharedStrings.xml", ET.tostring(strings))
    return blob.getvalue()


class Checks(unittest.TestCase):
    def ask(self, *args, index=INDEX, report=REPORT, changes=None, code=0,
            now=datetime(2026, 12, 23), blob=None, final=cli.SOURCE_URL,
            report_url=cli.BASE + RELEASE["PageLink"], book_url=cli.BASE + BOOK):
        data = workbook(changes) if blob is None else blob
        replies = [index if isinstance(index, Exception) else (index.encode(), "text/html", final),
                   (report.encode(), "text/html", report_url),
                   (data, "application/octet-stream", book_url)]
        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep"), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            clock.now.return_value = now
            out = cli.read([*args, "--json"])
        self.assertTrue(out["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(out.get("error", {}).get("code", 0), code, out.get("error"))
        if code:
            self.assertEqual(out["results"], [])
        return out

    def test_values(self):
        data = self.ask("--region", "Canterbury")
        self.assertEqual(data["meta"]["latest_data"], "2025-06-30")
        self.assertTrue(data["meta"]["paging_complete"])
        self.assertEqual(data["meta"]["total"], len(cli.REGIONS) * 3)
        wheat, barley, maize = data["results"]
        self.assertEqual(wheat["tonnes"], dict(previous=362900, current=361600, change_percent=-0.4))
        self.assertEqual(barley["hectares"]["current"], 29300)
        self.assertEqual(maize["crop"], "maize grain")
        data = self.ask("--region", "WAIKATO", "--crop", "maize")
        self.assertEqual(data["results"][0]["tonnes"]["change_percent"], -39.1)

    def test_suppression(self):
        wheat, barley, _ = self.ask("--region", "Northland")["results"]
        self.assertEqual(wheat["tonnes"], dict(previous=None, current="-", change_percent=None))
        self.assertEqual(barley["hectares"], dict(previous="-", current="-", change_percent=-21.4))
        for row in self.ask("--region", "Nelson")["results"]:
            self.assertEqual(row["hectares"], dict(previous="-", current=None, change_percent=None))

    def test_names(self):
        for region in ("North Island", "South Island", "New Zealand", "NZ"):
            row, = self.ask("--region", region, "--crop", "Maize–grain")["results"]
            self.assertEqual(row["region"], "Total " + ("New Zealand" if region == "NZ" else region))
            self.assertEqual(row["crop"], "maize grain")
        row, = self.ask("--region", "Hawke’s Bay", "--crop", "WHEAT")["results"]
        self.assertEqual(row["region"], "Hawke's Bay")
        row, = self.ask("--region", "Manawatū Whanganui", "--crop", "barley",
                        changes={"A17": "Manawatu–Whanganui"})["results"]
        self.assertEqual(row["region"], "Manawatu–Whanganui")

    def test_partial(self):
        for changes, region, crop in (({"E10": "X"}, "Northland", "wheat"),
                                      ({"H55": None}, "Total New Zealand", "maize"),
                                      ({"J21": "900"}, "Nelson", "barley"),
                                      ({"A12": "Waikato South"}, "Waikato", "wheat")):
            data = self.ask(changes=changes)
            meta = data["meta"]
            self.assertTrue(meta["partial"])
            self.assertEqual(meta["skipped_count"], 2 if "A12" in changes else 1)
            self.assertEqual(len(data["results"]) + meta["skipped_count"], 60)
            self.assertIn(region + ", " + crop, meta["skipped"][0])
            self.ask("--region", region, "--crop", crop, changes=changes, code=6)
        self.assertEqual(self.ask(changes={"E10": "#N/A"})["meta"]["skipped_count"], 1)

    def test_changes(self):
        for changes in ({"C5": None}, {"A12": "Other", "A13": None}, {"F7": "Acres"},
                        {"C34": "2023"}, {"B60": ""}):
            with self.subTest(changes=changes):
                self.ask(changes=changes, code=6)
        for index in ("", INDEX[:-8], INDEX.replace("2025-05", "2026-05"),
                      INDEX.replace("pageLength&quot;: 2", "pageLength&quot;: 3"),
                      INDEX.replace("currentPage&quot;: 1", "currentPage&quot;: 2")):
            self.ask(index=index, code=6)
        self.ask(report=REPORT.replace("2025.xlsx", "2024.xlsx"), code=6)
        self.ask(blob=b"broken", code=6)
        self.assertIn("Stale", self.ask(now=datetime(2028, 1, 1))["meta"]["scope"])
        self.ask(now=datetime(2026, 3, 1), code=6)

    def test_duplicate_region_in_panel(self):
        changes = {"A23": "Cānterbury"}
        self.ask("--region", "Canterbury", "--crop", "wheat", changes=changes, code=6)
        out = self.ask("--region", "Canterbury", changes=changes)
        self.assertEqual([r["crop"] for r in out["results"]], ["maize grain"])
        self.assertEqual(out["meta"]["skipped_count"], 4)

    def test_index_redirect(self):
        self.ask(report_url=cli.BASE, code=6)
        self.ask(book_url=cli.BASE, code=6)
        path, query = cli.SOURCE_URL.split("?")
        self.ask(final=path.rstrip("/") + "?" + "&".join(reversed(query.replace("+", "%20").split("&"))))
        for final in (path, cli.SOURCE_URL.replace("start=0", "start=12"),
                      cli.SOURCE_URL.replace("categoryFiltersID=139&", ""),
                      cli.SOURCE_URL + "&start=12", cli.SOURCE_URL.replace("publications", "other")):
            self.ask(code=6, final=final)
        self.ask(code=6, index=page(PageLink="/publications/", Pagination={}, PaginatedBlockPages=[]))

    def test_malformed_block(self):
        self.ask(report=page(**RELEASE, PageBlocks=[None]), code=6)

    def test_errors(self):
        for field in ("--region", "--crop"):
            self.ask(field, "missing", code=2)
            self.ask(field, " ", code=2)
        self.ask(index=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(index=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(index=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("grain tests failed")
    report["checks"].append("grain fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
