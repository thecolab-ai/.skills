#!/usr/bin/env python3
"""Exercise the national register snapshot without network calls."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import zlib

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = "".join(SAMPLE["page"])
VALUES = SAMPLE["values"]


def sample_pdf(values):
    rows = []
    for value in values:
        text = value.replace("(", r"\(").replace(")", r"\)").replace("’", r"\222")
        rows.append(f"[({text})]TJ\n")
    body = zlib.compress("".join(rows).encode("ascii"))
    return (b"%PDF-1.7\n/Type/Page/Contents[1 0 R]\n1 0 obj\n<</Filter/FlateDecode/Length "
            + str(len(body)).encode() + b">>stream\r\n" + body + b"\nendstream\n%%EOF")


class Checks(unittest.TestCase):
    def ask(self, *args, page=PAGE, pdf=None, code=0, year=2026, index_url=None, pdf_url=None):
        response = sample_pdf(VALUES) if pdf is None else pdf
        def fetch(url, **kwargs):
            if isinstance(page, Exception):
                raise page
            if url == cli.INDEX:
                return page.encode(), "text/html", index_url or url
            return response, "application/pdf", pdf_url or url

        with patch.object(cli.nztime, "now") as clock, \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
            clock.return_value = datetime(year, 12, 24)
            data = cli.read([*args, "--json"])
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(data.get("error", {}).get("code", 0), code)
        if code:
            self.assertEqual(data["results"], [])
        return data

    def test_regions(self):
        self.assertIn("year has passed", self.ask(year=2028)["meta"]["scope"])
        data = self.ask("--region", "hawke's bay")
        self.assertEqual(data["meta"]["register_year"], 2026)
        self.assertEqual(data["meta"]["prediction_year"], 2027)
        self.assertEqual(data["meta"]["total"], 11)
        self.assertEqual(data["meta"]["national_planted_ha"], 42357)
        self.assertEqual(data["meta"]["regional_planted_sum_ha"], 42356)
        self.assertEqual(data["results"][0]["producing_ha"], 3846)
        self.assertEqual(self.ask("--region", "Marlborough")["results"][0]["planted_ha"], 31776)
        self.assertEqual(self.ask("--region", "Waikato")["results"][0]["planted_share"], "<1%")

    def test_national_context(self):
        data = self.ask("--region", "Waikato / Bay–of–Plenty")
        self.assertEqual([r["region"] for r in data["results"]], ["WAIKATO/BAY OF PLENTY"])
        meta = data["meta"]
        self.assertEqual(meta["national_producing_ha"], 41314)
        self.assertEqual(meta["regional_producing_sum_ha"], 41313)
        self.assertIn("producing area differs", meta["scope"])
        self.assertEqual(meta["listing_date"], "2026-12-23")
        self.assertEqual((meta["vineyard_count"], meta["average_planted_ha"]), (1977, 22))
        groups = meta["varieties"]
        self.assertEqual(groups["white"]["planted_ha"], 35991)
        self.assertEqual(groups["red"]["planted_ha"], 6366)
        self.assertEqual(groups["white"]["shares"]["SAUVIGNON BLANC"], "84%")
        self.assertEqual(groups["red"]["shares"]["PINOT NOIR"], "76%")
        self.assertEqual(groups["red"]["shares"]["OTHER"], "4%")
        with patch.object(cli, "read", return_value=data), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main([]), 0)
            for term in ("41314 ha", "41313 ha", "1977 vineyards", "within red", "PINOT NOIR 76%", "2026-12-23"):
                self.assertIn(term, out.getvalue())
        self.ask(page=PAGE.replace("in 2027.</p>", "in 2026.</p>"), code=6)
        self.ask(pdf=sample_pdf([s.replace("6,366ha", "6,365ha") for s in VALUES]), code=6)

    def test_partial_varieties(self):
        pdf = sample_pdf([s.replace("SYRAH 6%", "SYRAH ") for s in VALUES])
        data = self.ask(pdf=pdf)
        red = data["meta"]["varieties"]["red"]
        self.assertEqual(red["skipped_count"], 1)
        self.assertEqual(red["skipped"], ["SYRAH"])
        self.assertEqual(red["shares"]["MERLOT"], "11%")
        self.assertEqual(red["shares"]["CABERNET SAUVIGNON"], "3%")
        self.ask(pdf=sample_pdf([s.replace("SYRAH", "MERLOT") for s in VALUES]), code=6)
        self.assertEqual(data["meta"]["regional_producing_sum_ha"], 41313)
        with patch.object(cli, "read", return_value=data), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main([]), 0)
            self.assertIn("Skipped red varieties | 1 | SYRAH", out.getvalue())

    def test_partial(self):
        for old, new, name in [("1,508 ha", "1,508", "NORTH CANTERBURY"), ("3,846", "8,000", "HAWKE’S BAY")]:
            pdf = sample_pdf([s.replace(old, new) for s in VALUES])
            data = self.ask(pdf=pdf)
            meta = data["meta"]
            self.assertEqual(meta["skipped"], [name])
            self.assertEqual((meta["total"], meta["returned"], meta["skipped_count"]), (11, 10, 1))
            self.assertIsNone(meta["regional_planted_sum_ha"])
            self.assertIsNone(meta["regional_producing_sum_ha"])
            self.assertNotIn("differs", meta["scope"])
            self.assertEqual(self.ask("--region", "Nelson", pdf=pdf)["results"][0]["producing_ha"], 856)
            self.ask("--region", name, pdf=pdf, code=6)
            with patch.object(cli, "read", return_value=data), redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main([]), 0)
                self.assertIn("Skipped | 1 | " + name, out.getvalue())
                self.assertNotIn("None ha", out.getvalue())

    def test_changes(self):
        for old, new in [("2027", "2024"), ("2026", "2023"), ("</html>", ""),
                         ("</html>", '<a rel="next"></a></html>')]:
            self.ask(page=PAGE.replace(old, new), code=6)
        self.ask(index_url=cli.INDEX.rstrip("/"))
        self.ask(index_url=cli.INDEX + "archive/", code=6)
        self.ask(pdf_url=cli.INDEX, code=6)
        self.ask(pdf=b"", code=6)
        self.ask(page=PAGE.replace("</html>", '<a href="?page=2">More</a></html>'), code=6)
        self.ask(page=PAGE.replace("</html>", '<a rel="nofollow next" href="/p/2">More</a></html>'), code=6)
        self.ask(page="<template>" + PAGE.replace("</html>", "</template></html>"), code=6)
        self.ask(page="", code=6)
        for old, new in [("PRODUCING", "AREA"), ("2027", "2025"),
                         ("NORTHLAND", "AUCKLAND")]:
            self.ask(pdf=sample_pdf([s.replace(old, new) for s in VALUES]), code=6)
        self.ask(pdf=sample_pdf(VALUES)[:-25], code=6)
        self.ask(pdf=sample_pdf(VALUES).replace(b"FlateDecode", b"Other"), code=6)

    def test_pagination(self):
        for target in ("/archive/page/2/", "page/2/"):
            self.ask(page=PAGE.replace("</html>", f'<a href="{target}">Next</a></html>'), code=6)

    def test_extra_pdf_page(self):
        second = b"2 0 obj\n<< /Type /Page /Contents 3 0 R >>\nendobj\n%%EOF"
        self.ask(pdf=sample_pdf(VALUES).replace(b"%%EOF", second), code=6)

    def test_unknown_variety(self):
        self.ask(pdf=sample_pdf([s.replace("SYRAH 6%", "SYRAH 5%GAMAY 1%") for s in VALUES]), code=6)

    def test_national_producing_exceeds_planted(self):
        err = self.ask(page=PAGE.replace("41,314ha", "51,314ha"), code=6)
        self.assertNotIn("national_producing_ha", err["meta"])

    def test_unexpected_reply(self):
        self.ask(page=cli.nzfetch.UnexpectedReply("changed content"), code=6)

    def test_errors(self):
        for arg in ("zzz", " "):
            self.ask("--region", arg, code=2)
        self.ask(page=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(page=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(page=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output).run(suite)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("vineyard tests failed")
    report["checks"].append("vineyard fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
