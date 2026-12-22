#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from treasury_workbooks import ComparisonError, compare_key_indicators  # noqa: E402

CPI = "CPI inflation (annual % change)"
CPI_REWORDED = "CPI inflation (annual % change, June quarter)"
# Published values: Budget 2026 and the pre-election update 2026, key indicators table.
BUDGET = {"OBEGALx ($billions)": (-9.3, -11.441), CPI: (2.7, 1.6)}
PRE_ELECTION = {"OBEGALx ($billions)": (-9.3, -6.8), CPI_REWORDED: (2.7, 1.9), "OBEGAL ($billions)": (-14.0, -8.7)}


def records(table):
    return [
        {"measure": label.split(" (")[0], "measure_key": label.split(" (")[0].casefold(), "definition": label,
         "unit": "percent" if "%" in label else "NZD billion", "period": f"{year}-06-30", "period_label": str(year),
         "period_basis": "Year ending 30 June", "forecast_status": status, "value": value,
         **{field: "x" for field in ("publication_title", "publication_url", "workbook_url", "sheet", "row",
                                     "column", "cell", "provenance", "source_url", "retrieved_at")}}
        for label, values in table.items()
        for year, status, value in ((2025, "actual", values[0]), (2027, "forecast", values[1]))
    ]


class RewordedLine(unittest.TestCase):
    def compare(self, after):
        return {row["measure"]: row for row in compare_key_indicators(records(BUDGET), records(after))}

    def left_out(self, after):
        from treasury_workbooks import align_definitions
        return {row["measure_key"]: row["reason"] for row in align_definitions(records(BUDGET), records(after))[1]}

    def test_known_rename_is_compared_and_labelled(self):
        rows = self.compare(PRE_ELECTION)
        self.assertEqual(rows["CPI inflation"]["delta"], 0.3)
        self.assertEqual(rows["CPI inflation"]["to_definition"], CPI_REWORDED)
        self.assertTrue(rows["CPI inflation"]["alignment"].startswith("known renamed"))
        self.assertEqual(rows["OBEGALx"]["delta"], 4.641)

    def test_unknown_rewording_is_left_out_and_the_rest_compared(self):
        after = {"OBEGALx ($billions)": (-9.3, -6.8), "CPI inflation (annual average % change)": (2.7, 1.9)}
        self.assertEqual(set(self.compare(after)), {"OBEGALx"})
        self.assertEqual(self.left_out(after), {"cpi inflation": "definition, unit or period basis changed"})

    def test_known_rename_with_different_actuals_is_left_out(self):
        self.assertIn("actuals differ", self.left_out({**PRE_ELECTION, CPI_REWORDED: (2.4, 1.9)})["cpi inflation"])

    def test_line_in_one_publication_only_is_reported(self):
        self.assertEqual(self.left_out(PRE_ELECTION), {"obegal": "published only in the later publication"})

    def test_line_without_a_shared_forecast_is_reported(self):
        from treasury_workbooks import without_shared_forecast
        after = records(BUDGET)
        for row in after:
            if row["measure"] == "CPI inflation" and row["forecast_status"] == "forecast":
                row["period"] = "2031-06-30"
        self.assertEqual({row["measure"] for row in compare_key_indicators(records(BUDGET), after)}, {"OBEGALx"})
        self.assertEqual([(row["measure_key"], row["reason"]) for row in without_shared_forecast(records(BUDGET), after)],
                         [("cpi inflation", "no forecast period is in both publications")])
        self.assertEqual(without_shared_forecast(records(BUDGET), records(BUDGET)), [])

    def test_clipped_comparison_is_labelled(self):
        import cli
        publication, workbook = {"title": "x", "url": "https://www.treasury.govt.nz/x"}, {"url": "https://www.treasury.govt.nz/x.xlsx"}
        out = io.StringIO()
        with mock.patch.object(cli, "get_publications", return_value=("", [])), mock.patch.object(cli, "resolve_publication", return_value=publication), \
                mock.patch.object(cli, "get_resources", return_value=[]), mock.patch.object(cli, "select_charts_workbook", return_value=workbook), \
                mock.patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"", "", "x")), \
                mock.patch.object(cli, "parse_key_indicators", side_effect=[records(BUDGET), records(PRE_ELECTION)]), \
                mock.patch.object(sys, "argv", ["cli.py", "compare", "--from", "a", "--to", "b", "--limit", "1", "--json"]), \
                contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(), 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(len(payload["data"]), 1)
        self.assertTrue(any("showing 1 of 2" in line for line in payload["warnings"]), payload["warnings"])

    def test_nothing_comparable_is_an_error(self):
        with self.assertRaises(ComparisonError):
            self.compare({"OBEGALx (% of GDP)": (-2.0, -1.5)})


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(RewordedLine))
    result["checks"].append("reworded_line")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
