#!/usr/bin/env python3
"""Exercise Coalgate's report layout and rejection paths offline."""
import contextlib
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
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
INDEX = "<html>" + "".join(SAMPLE["links"]) + "</html>"


def sample_pdf(lines):
    blocks = []
    for i, line in enumerate(lines):
        if line == "Large $250 - $390":
            blocks.extend("BT" + part + "ET" for part in SAMPLE["large_lamb_blocks"])
        else:
            blocks.append(f"BT 1 0 0 1 231.89 {730 - i * 40} Tm [({line})] TJ ET")
    content = zlib.compress("\n".join(blocks).encode("ascii"))
    header = ("%PDF-1.7\n<</Type/Page/MediaBox[ 0 0 612 792] /Contents 4 0 R>>\n"
              f"4 0 obj\n<</Filter/FlateDecode/Length {len(content)}>>\nstream\n")
    return header.encode("ascii") + content + b"\nendstream\nendobj\n%%EOF"


PDF = sample_pdf(SAMPLE["lines"])


class Checks(unittest.TestCase):
    def ask(self, *args, page=INDEX, pdf=PDF, now=datetime(2026, 12, 23), code=0):
        out = io.StringIO()
        replies = iter((page, pdf))

        def fetch(url, **options):
            body = next(replies)
            if isinstance(body, Exception):
                raise body
            if isinstance(body, str):
                body = body.encode()
            return body, "", url

        with patch.object(cli, "datetime", wraps=datetime) as clock, contextlib.redirect_stdout(out), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
            clock.now.return_value = now
            self.assertEqual(cli.main([*args, "--json"]), code, out.getvalue()[:200])
        data = json.loads(out.getvalue())
        self.assertTrue(data["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual(data["error"]["code"], code)
            self.assertEqual(data["results"], [])
        return data

    def test_ranges(self):
        data = self.ask()
        self.assertEqual(data["meta"]["latest_data"], "2026-12-17")
        self.assertEqual(data["meta"]["total"], 9)
        self.assertEqual(data["results"][0], dict(stock="Prime Lambs", size="Large", low=250, high=390))
        self.assertEqual(self.ask("--stock", "prime-ewes")["results"][1]["low"], 230)
        self.assertEqual(self.ask("--stock", "store-lambs")["results"][-1]["high"], 100)

    def test_size_and_names(self):
        row, = self.ask("--stock", "“Prīme–Ewes”", "--size", "medium")["results"]
        self.assertEqual(row, dict(stock="Prime Ewes", size="Medium", low=230, high=300))
        self.assertEqual(len(self.ask("--size", " LARGE ")["results"]), 3)
        self.assertEqual(self.ask("--stock", "store lambs")["meta"]["total"], 3)
        self.ask("--size", "unknown", code=2)

    def test_market_comments(self):
        lines = SAMPLE["lines"].copy()
        lines[3] = "Large $250 - $391"  # Use a relative position below the new prose.
        lines[3:3] = ["A small yarding", "today.", "31"]
        lines.insert(10, "A larger yarding.")
        data = self.ask("--stock", "prime lambs", pdf=sample_pdf(lines))
        self.assertEqual(data["meta"]["market_comments"], {"Prime Lambs": "A small yarding today."})
        lines[7] = "Medium $215 - $1"
        with patch.object(cli, "fetch_report", side_effect=[INDEX.encode(), sample_pdf(lines)]), \
                patch.object(cli, "datetime", wraps=datetime) as clock, \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            clock.now.return_value = datetime(2026, 12, 23)
            self.assertEqual(cli.main([]), 0)
        self.assertIn("A small yarding today.", out.getvalue())
        self.assertIn("Skipped 1", err.getvalue())
        self.assertIn("Medium", err.getvalue())
        lines[3] = "A price of $100"
        self.assertNotIn("Prime Lambs", self.ask(pdf=sample_pdf(lines))["meta"]["market_comments"])

    def test_size_in_comment_or_duplicate(self):
        lines = SAMPLE["lines"].copy()
        lines.insert(7, "Large - demand was strong.")
        data = self.ask("--stock", "prime-ewes", "--size", "large", pdf=sample_pdf(lines))
        self.assertEqual(data["results"][0]["low"], 300)
        self.assertEqual(data["meta"]["market_comments"]["Prime Ewes"], lines[7])
        lines[7] = "Large: $100 - $150"
        self.ask("--stock", "prime-ewes", "--size", "large", pdf=sample_pdf(lines), code=6)

    def test_yarding_and_commentary(self):
        for heading in ("Prime Lambs - 800 Spring Lambs - 1650 Hoggets",
                        "Prime Lambs: 750 Hoggets / 500 Spring"):
            lines = SAMPLE["lines"].copy()
            lines[2] = heading
            lines.insert(7, "Top Ewes made $400 but a pen fetched more.")
            lines.insert(8, "Prices firmed on last week $5-10.")
            lines.insert(12, "$5.60 - $5.80 kg if tidy.")
            with self.subTest(heading=heading):
                rows = self.ask(pdf=sample_pdf(lines))["results"]
                self.assertEqual(len(rows), 9)
                self.assertEqual(rows[0]["heading"], heading)
                self.assertEqual(rows[3]["high"], 370)

    def test_printed_pdf(self):
        lines = (ROOT / "tests/fixtures/no-store-lambs.txt").read_text().splitlines()
        page = INDEX.replace("17_December", "10_November").replace("10_December", "5_November")
        # Print to PDF uses hex glyphs, top-down positions and a ToUnicode map.
        def printed(lines):
            codes = {c: f"{i:04X}" for i, c in enumerate(sorted(set("".join(lines))), 1)}
            mapping = " ".join(f"<{v}> <{ord(c):04X}>" for c, v in codes.items())
            blocks = []
            for i, line in enumerate(lines):
                glyphs = "".join(f"<{codes[c]}>-0.1" for c in line)
                blocks.append(f"BT 1 0 0.000000 -1 6332.4 {2000+i*400} Tm [{glyphs}] TJ ET")
            content = zlib.compress("\n".join(blocks).encode("ascii"))
            header = ("%PDF-1.7\n<<\n/Contents [ 35 0 R ]\n/MediaBox [ 0.0 0.0 595.32001 841.92004 ]\n"
                      f"/Type /Page\n>>\n{len(codes)} beginbfchar {mapping} endbfchar\n"
                      f"35 0 obj\n<<\n/Filter /FlateDecode\n/Length {len(content)}\n>>\nstream\n")
            return header.encode("ascii") + content + b"\nendstream\nendobj\n%%EOF"

        pdf = printed(lines)
        rows = self.ask(page=page, pdf=pdf)["results"]
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0]["heading"], "Prime Lambs: 150")
        self.assertEqual(rows[3]["heading"], "Prime Ewes - 150")
        self.assertEqual(self.ask(page=page, pdf=printed([x.replace(" - ", " – ") for x in lines]))["results"], rows)
        result = self.ask("--stock", "store-lambs", page=page, pdf=pdf)
        self.assertEqual(result["results"], [])
        self.assertEqual(result["meta"]["not_offered"], ["Store Lambs"])
        self.ask(page=page, pdf=printed(lines[:-2] + lines[-1:]), code=6)
        self.ask(page=page, pdf=pdf.replace(b"beginbfchar", b"beginbfrange"), code=6)

    def test_redirect(self):
        url = cli.INDEX + "files/Post_Sales_Report_17_December_2026.pdf"
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PDF, "", url + "#page=1")):
            self.assertEqual(cli.fetch_report(url), PDF)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PDF, "", cli.INDEX)):
            with self.assertRaises(ValueError):
                cli.fetch_report(url)

    def test_pdf_spacing(self):
        self.ask(pdf=PDF.replace(b"/Type/Page/", b"/Type /Page\n/"))
        self.ask(pdf=PDF.replace(b"/Type/Page/", b"/Type/Page/Type /Page /"), code=6)

    def test_partial(self):
        for old, new in [("$100", "$10"), ("$165", "$165/kg"), ("$240", ""), ("Medium", "Other")]:
            pdf = sample_pdf([s.replace(old, new) for s in SAMPLE["lines"]])
            data = self.ask(pdf=pdf)
            count = 3 if old == "Medium" else 1
            self.assertEqual(len(data["results"]), 9 - count)
            self.assertEqual(data["meta"]["skipped_count"], count)
            self.assertTrue(data["meta"]["partial"])
            self.assertNotIn("not_offered", data["meta"])
        missing = SAMPLE["lines"].copy()
        missing.pop(4)
        for lines in (missing, SAMPLE["lines"][:4] + SAMPLE["lines"][3:]):
            pdf = sample_pdf(lines)
            meta = self.ask(pdf=pdf)["meta"]
            skipped, = meta["skipped"]
            self.assertEqual(skipped["stock"], "Prime Lambs")
            self.assertEqual(skipped["size"], "Medium" if lines == missing else "Large")
            failed = self.ask("--stock", "prime-lambs", "--size", skipped["size"], pdf=pdf, code=6)
            self.assertEqual(failed["meta"]["skipped"], [skipped])
            self.assertEqual(self.ask("--stock", "prime-ewes", pdf=pdf)["meta"]["total"], 3)
        self.ask(pdf=sample_pdf([s for s in SAMPLE["lines"] if "$" not in s]), code=6)

    def test_report_changes(self):
        for old, new in [("Prime Lambs", "Prime Lambs - 800 Cattle"),
                         ("17 December", "10 December"), ("Prime Ewes", "Store Lambs")]:
            self.ask(pdf=sample_pdf([s.replace(old, new) for s in SAMPLE["lines"]]), code=6)
        for bad in (b"", PDF[:-12], PDF.replace(b"FlateDecode", b"JPEG"),
                    PDF.replace(b"endstream", b"more"), sample_pdf(SAMPLE["lines"][:-1])):
            self.ask(pdf=bad, code=6)

    def test_index(self):
        for page in ("", INDEX[:-10], INDEX.replace("10_December", "20_December"),
                     INDEX.replace("<html>", "<html><link rel=next href='page/2'>"),
                     INDEX.replace("<html>", '<a rel="next">'), INDEX.replace("Post Sales", "Pre Sales")):
            self.ask(page=page, code=6)
        self.assertIn("28 days", self.ask(now=datetime(2027, 1, 21))["meta"]["note"])
        future = self.ask(now=datetime(2026, 12, 16), code=6)
        self.assertNotIn("old", future["error"]["message"])

    def test_errors(self):
        self.ask("--stock", "unknown", code=2)
        self.ask(page=cli.nzfetch.Blocked("wall"), code=4)
        self.ask(pdf=cli.nzfetch.FetchError("down"), code=5)
        err = self.ask(pdf=cli.nzfetch.RateLimited("429", retry_after="30"), code=4)
        self.assertEqual(err["error"]["retry_after"], "30")


def passed():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Checks)
    output = io.StringIO()
    with patch.object(cli.time, "sleep") as delay:
        result = unittest.TextTestRunner(stream=output).run(suite)
        delay.assert_called_with(3)
    if not result.wasSuccessful():
        print(output.getvalue())
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    import nztime
    assert cli.NZ is nztime.NZ
    assert not cli.age_warning(28)
    assert "This sale is over 28 days old" in cli.age_warning(29)
    report = audit_skill(ROOT)
    if not passed():
        report["ok"] = False
        report["errors"].append("sheep sale tests failed")
    report["checks"].append("sheep sale fixtures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
