#!/usr/bin/env python3
"""Check Frankton sale dates and PDF tables without network access."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import unittest
import zlib
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))


def stream(content, extra=b""):
    data = zlib.compress(content)
    return (b"<</Filter/FlateDecode/Length %d" % len(data) + extra + b">>stream\r\n" + data + b"\rendstream")


def pdf(first=None, second=None):
    """Minimal tagged stream layout, synthetic sale amounts."""
    records = {1: b"<</F8 2 0 R/F9 2 0 R>>", 2: b"<</ToUnicode 3 0 R>>",
               3: stream(b"1 beginbfrange\n<0003> <0061> <0020>\nendbfrange\n"
                         b"2 beginbfchar\n<0062> <0100>\n<0063> <2013>\nendbfchar")}
    for page, cells in enumerate([SAMPLE["first"] if first is None else first,
                                  SAMPLE["second"] if second is None else second]):
        output = b""
        for i, (kind, value) in enumerate(cells):
            key = i + (3 if page and kind == "H1" else 0)
            output += b"/%s <</MCID %d >> BDC\nBT\n/F8 16 Tf\n" % (kind.encode(), key)
            extra = {"Ā": 98, "–": 99}
            codes = b"".join(extra.get(c, ord(c)-29).to_bytes(2, "big") for c in value)
            if i % 2:
                output += b"<" + codes.hex().encode() + b"> Tj\nET\n"
            else:
                codes = codes.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
                output += b"(" + codes + b") Tj\nET\n"
        records[4+page] = stream(output, b"/Font 1 0 R")
        records[6+page] = b"/XObject<</X13 %d 0 R>>>>/Rotate 0/StructParents %d/Type/Page>>" % (4+page, page)
    return b"%PDF-1.4" + b"".join(b"\r%d 0 obj\r" % k + v + b"\rendobj" for k, v in records.items()) + b"\r%%EOF"


class Checks(unittest.TestCase):
    def ask(self, *args, index=SAMPLE["index"], blob=None, code=0, redirect=False, now=datetime(2026, 12, 24)):
        def response(url, **options):
            target = url.replace("//media/", "/media/")
            if redirect:
                target = cli.INDEX
            return (blob if blob is not None else pdf()), "application/pdf", target

        with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep"), \
                patch.object(cli, "fetch_text", side_effect=[index]), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=response):
            clock.now.return_value = now
            out = cli.read([*args, "--json"])
        self.assertTrue(out["meta"]["retrieved_at"].endswith("Z"))
        self.assertEqual(out.get("error", {}).get("code", 0), code, out.get("error"))
        if code:
            self.assertEqual(out["results"], [])
        return out

    def test_sales(self):
        data = self.ask()
        self.assertEqual(data["meta"]["latest_data"], "2026-12-22")
        self.assertEqual(data["meta"]["total"], 4)
        self.assertTrue(data["meta"]["paging_complete"])
        sheep, pig, angus, friesian = data["results"]
        self.assertEqual(sheep["sale_date"], "2026-12-22")
        self.assertEqual(pig["nzd_per_head"], "105")
        self.assertIsNone(sheep["nzd_per_kilo"])
        self.assertEqual(angus["sale_date"], "2026-12-21")
        self.assertEqual(angus["nzd_per_kilo"], "4.40 - 4.50")
        self.assertEqual(friesian["page"], 2)
        self.assertEqual(friesian["category"], "WEANER BULLS")
        self.assertEqual(friesian["average_weight_kg"], "102")
        self.assertEqual(self.ask("--query", "bull", "--stock", "cattle")["results"], [angus, friesian])

    def test_breed_and_class(self):
        for query in ("Angus weaner bulls", "WEANER–BULLS ‘Āngus’", "bulls Angus x"):
            row, = self.ask("--query", query)["results"]
            self.assertEqual(row["name"], "Angus x")
        self.ask("--query", "Angus Friesian", code=2)

    def test_source_characters(self):
        first = SAMPLE["first"]
        blob = pdf(first[:-4] + [["P", "Āngus x"], ["P", "100–110"]] + first[-2:])
        row, = self.ask("--query", "angus", blob=blob)["results"]
        self.assertEqual((row["name"], row["average_weight_kg"]), ("Āngus x", "100–110"))

    def test_previous(self):
        index = SAMPLE["index"]
        first = index[index.index("<tr><td>"):index.index("</table>")]
        newer = first.replace("21st & 22nd", "28th & 29th").replace("21 & 22", "28 & 29")
        standalone = "<tr><td>Frankton Dairy Beef Weaner Sale</td><td>24th December 2026</td></tr>"
        both = index.replace(first, newer + standalone + first)
        now = datetime(2026, 12, 31)
        data = self.ask("--previous", index=both, now=now)
        self.assertIn("Previous combined", data["meta"]["scope"])
        self.assertIn("21%20%26%2022", data["meta"]["source_url"])
        self.ask("--previous", code=6)
        self.ask("--previous", index=index.replace(first, first + first), code=6)
        self.ask("--previous", index=index.replace(first, first + newer), now=now, code=6)

    def test_month_boundary(self):
        index = SAMPLE["index"].replace("21st & 22nd December", "30th June & 1st July")
        days = cli.latest(index, datetime(2026, 12, 24).date())[1]
        self.assertEqual([d.isoformat() for d in days], ["2026-06-30", "2026-07-01"])
        self.ask(index=index, code=6)

    def test_isolated_amount_errors(self):
        first = SAMPLE["first"]
        damaged = pdf(first[:-2] + [["P", "4.20 - 3.25"], first[-1]])
        data = self.ask(blob=damaged)
        self.assertEqual([r["name"] for r in data["results"]], ["Ewes", "Porkers", "Friesian"])
        meta = data["meta"]
        self.assertTrue(meta["partial"])
        self.assertEqual((meta["skipped_count"], meta["total"]), (1, 4))
        self.assertIn("p1 WEANER BULLS Angus x", meta["skipped"][0])
        with patch.object(cli, "read", return_value=data), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main([]), 0)
        self.assertIn("Skipped 1", out.getvalue())
        self.assertIn("Angus x", out.getvalue())
        self.ask("--query", "Angus", blob=damaged, code=6)
        blank = pdf(first[:-1] + [["P", " "]])
        self.assertIn("Angus x", self.ask(blob=blank)["meta"]["skipped"][0])
        bad_head = pdf(first[:3] + [["P", "TBC"]] + first[4:])
        self.assertIn("sheep Ewes", self.ask(blob=bad_head)["meta"]["skipped"][0])
        self.ask("--stock", "sheep", blob=bad_head, code=6)

    def test_unexpected_pager(self):
        self.ask(index=SAMPLE["index"].replace("</html>", "<link rel='alternate next'></html>"), code=6)

    def test_header_in_price_column(self):
        # A dropped head price must not consume the next H3 heading and
        # assign the following row to the preceding class.
        first = SAMPLE["first"]
        shifted = first[:-1] + [["H3", "STEERS"], ["H4", "Hereford"],
                                ["H4", "500"], ["H4", "5.00"], ["H4", "2500"]]
        self.ask("--query", "Hereford weaner bulls", blob=pdf(shifted), code=6)

    def test_pdf_unavailable(self):
        with patch.object(cli, "fetch_text", return_value=SAMPLE["index"]), \
                patch.object(cli.time, "sleep"), \
                patch.object(cli, "checked_bytes", side_effect=cli.nzfetch.FetchError("down")), \
                patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 24)
            data = cli.read([])
        self.assertEqual(data["error"]["code"], 5)
        self.assertEqual(data["results"], [])
        self.assertTrue(data["meta"]["source_url"].endswith(".pdf"))

    def test_redirect(self):
        self.ask(redirect=True, code=6)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                SAMPLE["index"].encode(), "text/html", cli.INDEX + "/other")):
            self.assertEqual(cli.read([])["error"]["code"], 6)

    def test_changes(self):
        first, second = SAMPLE["first"], SAMPLE["second"]
        for blob in (b"", pdf()[:-5], pdf(first[:-1]), pdf(first[1:]), pdf(second=second[:-3]),
                     pdf(second=second[:4] + [["H3", "STEERS ctd"]] + second[5:]),
                     pdf(second=second[:-2] + [["H1", "December 2025"], second[-1]])):
            self.ask(blob=blob, code=6)
        index = SAMPLE["index"]
        for changed in ("", index[:-10], index.replace("December", "October"), index.replace("2026", "2027"),
                        index.replace("admin.", "elsewhere."), index.replace("Cattle", "Unknown"),
                        '<a rel="next">' + index):
            self.ask(index=changed, code=6)

    def test_holiday_gap(self):
        self.assertIn("28 days", self.ask("--query", "Büll", now=datetime(2027, 1, 31))["meta"]["scope"])

    def test_errors(self):
        for field in ("--stock", "--query"):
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
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("sale tests failed")
    report["checks"].append("sale fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
