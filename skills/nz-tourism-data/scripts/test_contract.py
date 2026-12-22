#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline checks on rows cut from the source file."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402

FILE = (SKILL / "tests/fixtures/accommodation.csv").read_text(encoding="utf-8")
PAGE = '<a href="/assets/adp/ADP_All_Measures.csv">All measures</a>'


class Accommodation(unittest.TestCase):
    def run_cli(self, *argv, text=FILE, page=PAGE, json_flag=True):
        def fetch(value):
            def answer(url, **_):
                if isinstance(value, Exception):
                    raise value
                return value
            return answer

        out = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_text", fetch(page)), \
                mock.patch.object(cli.nzfetch, "fetch_bytes", fetch((text.encode(), "", cli.FILE) if isinstance(text, str) else text)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([*argv, *(["--json"] if json_flag else [])])
        return code, json.loads(out.getvalue()) if json_flag else out.getvalue()

    def rows(self, *argv, **kw):
        code, payload = self.run_cli("accommodation", *argv, **kw)
        self.assertEqual(code, 0, payload)
        return payload["results"]

    def test_occupancy_for_one_month(self):
        row, = self.rows("Queenstown", "--property", "hotels", "--from", "2026-10")
        self.assertEqual((row["occupancy_rate_percent"], row["guest_nights"], row["data_quality"]), (78.8, 172300, "High"))
        self.assertEqual((row["area_type"], row["month"]), ("tourism region", "2026-10"))

    def test_country_is_the_default(self):
        self.assertEqual({(r["area_type"], r["area"]) for r in self.rows()}, {("country", "Total New Zealand")})
        self.assertEqual(self.rows("--from", "2026-10")[0]["guest_arrivals"], 1647600)

    def test_withheld_is_never_zero(self):
        row = self.rows("Chatham Islands", "--from", "2026-10")[0]
        self.assertEqual((row["occupancy_rate_percent"], row["guest_nights"], row["establishments"]), ("withheld", "withheld", 3))
        self.assertEqual(cli.reading("0", "c", False), "withheld")
        self.assertEqual(cli.reading("0", "na", True), "no data")
        self.assertEqual(cli.reading("1.00E+05", "", False), 100000)

    def test_same_name_in_two_area_types(self):
        self.assertEqual({r["area_type"] for r in self.rows("Rotorua", "--from", "2026-10")}, {"tourism region", "council district"})

    def test_months_past_the_data_are_flagged_or_refused(self):
        code, payload = self.run_cli("accommodation", "--from", "2026-10", "--to", "2030-01")
        self.assertIn("newest month published is 2026-10", payload["meta"]["warnings"][-1])
        self.assertEqual(self.run_cli("accommodation", "--from", "2030-01")[0], 2)

    def test_months_before_the_data_are_flagged(self):
        first = self.run_cli("accommodation", "--to", "2026-10")[1]["meta"]["first_month"]
        payload = self.run_cli("accommodation", "--from", "2019-01", "--to", "2030-01")[1]
        self.assertIn(f"first month published is {first}", payload["meta"]["warnings"][-2])
        self.assertIn("newest month published is 2026-10", payload["meta"]["warnings"][-1])
        self.assertFalse(any("first month" in w for w in self.run_cli("accommodation", "--from", first)[1]["meta"].get("warnings", [])))

    def test_bad_input(self):
        for argv in (("Narnia",), ("Rotorua District", "--property", "hotels"), ("--from", "2026-13"), ("--from", "2026-10", "--to", "2026-09"),
                     ("Queenstown", "--property", "igloos")):
            code, payload = self.run_cli("accommodation", *argv)
            self.assertEqual((code, payload["results"]), (2, []), argv)

    def test_changed_or_cut_file_fails(self):
        lines = FILE.splitlines()
        for text in (FILE.replace("Occupancy rate", "Occupancy"), FILE.replace("Value,Flag", "Flag,Value", 1), "\n".join(lines[:-1]),
                     "\n".join([*lines, lines[-1]]), FILE.replace(",High,", ",High,x"), "<html>Moved</html>", lines[0],
                     FILE.replace("Queenstown RTO,Hotels,Occupancy rate,0.788", "Queenstown RTO,Hotels,Occupancy rate,lots")):
            code, payload = self.run_cli("accommodation", "Queenstown", "--property", "hotels", text=text)
            self.assertEqual((code, payload["results"]), (6, []))

    def test_stale_file_and_paused_series_are_flagged(self):
        old = "\n".join([line.replace("2026", "2023").replace("2025", "2022") for line in FILE.splitlines()])
        payload = self.run_cli("accommodation", text=old, page=PAGE + "<p>MBIE is pausing future publication of this series.</p>")[1]
        self.assertTrue(payload["meta"]["warnings"][0].startswith("STALE"))
        self.assertIn("pausing", payload["meta"]["warnings"][1])

    def test_blocked_down_or_moved(self):
        self.assertEqual(self.run_cli("areas", text=cli.nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.run_cli("areas", page=cli.nzfetch.FetchError("down"))[0], 5)
        self.assertEqual(self.run_cli("areas", page="<p>Moved</p>")[0], 6)

    def test_areas(self):
        self.assertIn({"area": "Queenstown RTO", "area_type": "tourism region"}, self.run_cli("areas")[1]["results"])


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Accommodation))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("accommodation_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
