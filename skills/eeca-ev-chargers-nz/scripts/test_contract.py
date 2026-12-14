#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import contextlib
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402

_spec = importlib.util.spec_from_file_location("eeca_ev_chargers_cli", SKILL_DIR / "scripts" / "cli.py")
cli = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cli)

# Trimmed captures of the EECA dashboard CSVs taken 2026-11-07 (renamed headers;
# district export with two "Region" columns).
CAPTURES = {
    "chargers": "chargers-2026-11.csv",
    "cofunded": "cofunded-2026-11.csv",
    "metrics-region": "metrics-region-2026-11.csv",
    "metrics-district": "metrics-district-2026-11.csv",
}


def capture(resource: str) -> str:
    return (FIXTURES / CAPTURES[resource]).read_text(encoding="utf-8-sig")


def run_cli(argv: list[str], overrides: dict[str, str] | None = None) -> dict:
    overrides = overrides or {}

    def fake_fetch(resource: str, timeout: int = 30):
        text = overrides.get(resource)
        if text is None:
            text = capture(resource)
        return cli.parse_csv(text, resource), "fixture://" + resource

    out = io.StringIO()
    with patch.object(cli, "fetch_csv_rows", side_effect=fake_fetch), contextlib.redirect_stdout(out):
        cli.main(argv)

    def reject_constant(token: str):
        raise ValueError(f"invalid JSON constant: {token}")

    return json.loads(out.getvalue(), parse_constant=reject_constant)


def run_cli_exit(argv: list[str], overrides: dict[str, str] | None = None) -> tuple[int, str, str]:
    overrides = overrides or {}

    def fake_fetch(resource: str, timeout: int = 30):
        text = overrides.get(resource)
        if text is None:
            text = capture(resource)
        return cli.parse_csv(text, resource), "fixture://" + resource

    out = io.StringIO()
    err = io.StringIO()
    rc = 0
    with (
        patch.object(cli, "fetch_csv_rows", side_effect=fake_fetch),
        contextlib.redirect_stdout(out),
        contextlib.redirect_stderr(err),
    ):
        try:
            cli.main(argv)
        except SystemExit as exc:
            rc = exc.code if isinstance(exc.code, int) else 1
    return rc, out.getvalue(), err.getvalue()


class CsvSchema(unittest.TestCase):
    def test_renamed_charger_points_column(self):
        rows = [cli.normalise_charger(r) for r in cli.parse_csv(capture("chargers"), "chargers")]
        self.assertEqual([r["points"] for r in rows], [1, 1, 2, 1])
        self.assertEqual(rows[0]["region"], "Auckland")

    def test_cofunded_renamed_id_and_points(self):
        rows = [cli.normalise_cofunded(r) for r in cli.parse_csv(capture("cofunded"), "cofunded")]
        self.assertEqual(rows[0]["application_id"], "01-001")
        self.assertEqual(rows[0]["points"], 24)

    def test_district_export_duplicate_region_header(self):
        rows = [cli.normalise_metric(r, "district") for r in cli.parse_csv(capture("metrics-district"), "metrics-district")]
        self.assertEqual([(r["name"], r["region"]) for r in rows],
                         [("Auckland", "Auckland"), ("Hamilton", "Waikato"), ("Taupo", "Waikato")])
        self.assertEqual(rows[0]["charge_points"], 470)
        self.assertAlmostEqual(rows[0]["bevs_per_charge_point"], 85.519, places=3)

    def test_legacy_headers_still_parse(self):
        text = "Region,Charge Points,Battery Electric Vehicles,BEVs per Charge Point\nAuckland,10,200,20\n"
        row = cli.normalise_metric(cli.parse_csv(text, "metrics-region")[0], "region")
        self.assertEqual((row["charge_points"], row["bevs_per_charge_point"]), (10, 20.0))

    def test_missing_column_is_schema_failure(self):
        with self.assertRaisesRegex(ValueError, "missing expected columns: Charge Points"):
            cli.parse_csv("Region,Points,Battery Electric Vehicles,BEVs per Charge Point\nAuckland,1,2,3\n", "metrics-region")
        with self.assertRaisesRegex(ValueError, "duplicate columns: Region"):
            cli.parse_csv("Region,Region,District,Charge Points,Battery Electric Vehicles,BEVs per Charge Point\n", "metrics-district")

    def test_region_summary_counts_points_and_ratio(self):
        data = run_cli(["summary", "--level", "region", "--region", "Auckland", "--json"])
        self.assertEqual(data["count"], 1)
        row = data["records"][0]
        self.assertEqual((row["name"], row["charge_points"], row["dc_fast_sites"]), ("Auckland", 4, 2))
        self.assertAlmostEqual(row["bevs_per_charge_point"], 40194 / 4)

    def test_district_summary_honours_region_filter(self):
        data = run_cli(["summary", "--level", "district", "--region", "Auckland", "--limit", "10", "--json"])
        self.assertEqual([r["name"] for r in data["records"]], ["Auckland"])
        self.assertEqual(data["records"][0]["dashboard_metric"]["region"], "Auckland")
        self.assertIsNotNone(data["records"][0]["bevs_per_charge_point"])


class CliBehavior(unittest.TestCase):
    def test_limit_computes_totals_before_slicing_chargers(self):
        # Fixture has 3 Auckland units totalling 4 charge points (1 + 1 + 2).
        data = run_cli(["chargers", "--region", "Auckland", "--limit", "1", "--json"])
        self.assertEqual(data["count"], 3)
        self.assertEqual(data["returned_count"], 1)
        self.assertTrue(data["truncated"])
        self.assertEqual(data["limit"], 1)
        self.assertEqual(data["charge_points"], 4)
        self.assertEqual(len(data["records"]), 1)

        # Default --limit 20 vs explicit --limit 25 on 25 matching rows (2 points each = 50).
        header = "UnitId,EVSEs (Charge Points),SiteId,Owner,Operator,DateFirstOperational,Current,KwRated,Address,Latitude,Longitude,Locality,Region,District,Connectors\n"
        rows = "".join(
            f"U-{i},2,Site-{i},Own,Op,2025-01-01,DC,50,Addr {i},-36.8,174.7,Auckland,Auckland,Auckland,[]\n"
            for i in range(25)
        )
        csv_25 = header + rows
        default_data = run_cli(["chargers", "--region", "Auckland", "--json"], {"chargers": csv_25})
        self.assertEqual(default_data["count"], 25)
        self.assertEqual(default_data["returned_count"], 20)
        self.assertTrue(default_data["truncated"])
        self.assertEqual(default_data["limit"], 20)
        self.assertEqual(default_data["charge_points"], 50)
        self.assertEqual(len(default_data["records"]), 20)

        explicit_data = run_cli(["chargers", "--region", "Auckland", "--limit", "25", "--json"], {"chargers": csv_25})
        self.assertEqual(explicit_data["count"], 25)
        self.assertEqual(explicit_data["returned_count"], 25)
        self.assertFalse(explicit_data["truncated"])
        self.assertEqual(explicit_data["charge_points"], 50)
        self.assertEqual(len(explicit_data["records"]), 25)

    def test_limit_computes_totals_before_slicing_other_commands(self):
        # Co-funded fixture has 2 rows totalling 28 charge points (24 + 4).
        cof = run_cli(["cofunded", "--limit", "1", "--json"])
        self.assertEqual(cof["count"], 2)
        self.assertEqual(cof["returned_count"], 1)
        self.assertTrue(cof["truncated"])
        self.assertEqual(cof["charge_points"], 28)
        self.assertEqual(len(cof["records"]), 1)

        # District metrics fixture has 3 rows.
        met = run_cli(["metrics", "--level", "district", "--limit", "1", "--json"])
        self.assertEqual(met["count"], 3)
        self.assertEqual(met["returned_count"], 1)
        self.assertTrue(met["truncated"])
        self.assertEqual(len(met["records"]), 1)

        # Region summary fixture has 2 regions (Auckland, Waikato).
        summ = run_cli(["summary", "--level", "region", "--limit", "1", "--json"])
        self.assertEqual(summ["count"], 2)
        self.assertEqual(summ["returned_count"], 1)
        self.assertTrue(summ["truncated"])
        self.assertEqual(len(summ["records"]), 1)

    def test_limit_rejects_zero_and_negative(self):
        for cmd in ("chargers", "metrics", "cofunded", "summary"):
            for bad in ("0", "-1", "-5"):
                rc, _out, err = run_cli_exit([cmd, "--limit", bad, "--json"])
                self.assertEqual(rc, 2, f"{cmd} --limit {bad} should exit 2, got {rc} ({err})")

    def test_min_kw_zero_excludes_unknown_kw(self):
        chargers_csv = (
            "UnitId,EVSEs (Charge Points),SiteId,Owner,Operator,DateFirstOperational,Current,KwRated,Address,Latitude,Longitude,Locality,Region,District,Connectors\n"
            "U-NONE,1,SiteA,Own,Op,,DC,,Addr,-36.8,174.7,Auckland,Auckland,Auckland,[]\n"
            "U-ZERO,1,SiteB,Own,Op,,AC,0,Addr,-36.8,174.7,Auckland,Auckland,Auckland,[]\n"
            "U-50,2,SiteC,Own,Op,,DC,50,Addr,-36.8,174.7,Auckland,Auckland,Auckland,[]\n"
        )
        cofunded_csv = (
            "AppId,EVSEs (Charge Points),Applicant,ProjectType,Status,GoLiveDate,KwRated,Address,Locality,Region,District,Latitude,Longitude\n"
            "A-NONE,1,AppA,LEVCF,Live,2024-01-01,,Addr,Auckland,Auckland,Auckland,-36.8,174.7\n"
            "A-ZERO,1,AppB,LEVCF,Live,2024-01-01,0,Addr,Auckland,Auckland,Auckland,-36.8,174.7\n"
            "A-50,2,AppC,LEVCF,Live,2024-01-01,50,Addr,Auckland,Auckland,Auckland,-36.8,174.7\n"
        )
        # No --min-kw includes all 3 rows including unknown kw_rated.
        all_ch = run_cli(["chargers", "--json"], {"chargers": chargers_csv})
        self.assertEqual([r["unit_id"] for r in all_ch["records"]], ["U-NONE", "U-ZERO", "U-50"])

        # --min-kw 0 excludes None, includes 0.0 and 50.0.
        kw0_ch = run_cli(["chargers", "--min-kw", "0", "--json"], {"chargers": chargers_csv})
        self.assertEqual([r["unit_id"] for r in kw0_ch["records"]], ["U-ZERO", "U-50"])
        self.assertEqual(kw0_ch["count"], 2)

        kw50_ch = run_cli(["chargers", "--min-kw", "50", "--json"], {"chargers": chargers_csv})
        self.assertEqual([r["unit_id"] for r in kw50_ch["records"]], ["U-50"])

        # Same for cofunded.
        kw0_cof = run_cli(["cofunded", "--min-kw", "0", "--json"], {"cofunded": cofunded_csv})
        self.assertEqual([r["application_id"] for r in kw0_cof["records"]], ["A-ZERO", "A-50"])

        # Same for summary: U-NONE (1 point) excluded when --min-kw 0 is given, leaving U-ZERO (1) + U-50 (2) = 3 points.
        kw0_sum = run_cli(["summary", "--level", "region", "--min-kw", "0", "--json"], {"chargers": chargers_csv})
        self.assertEqual(kw0_sum["records"][0]["units"], 2)
        self.assertEqual(kw0_sum["records"][0]["charge_points"], 3)

        # Non-finite or negative --min-kw fails closed with exit 2.
        for bad in ("nan", "inf", "-5"):
            rc, _out, _err = run_cli_exit(["chargers", "--min-kw", bad, "--json"])
            self.assertEqual(rc, 2)

    def test_district_rejected_at_region_level_and_allowed_at_district_level(self):
        for argv in (
            ["metrics", "--level", "region", "--district", "Hamilton", "--json"],
            ["metrics", "--district", "Hamilton", "--json"],
            ["summary", "--level", "region", "--district", "Hamilton", "--json"],
            ["summary", "--district", "Hamilton", "--json"],
        ):
            rc, _out, err = run_cli_exit(argv)
            self.assertEqual(rc, 2, f"{argv} should exit 2, got {rc} ({err})")
            self.assertIn("--level district", err)

        # Neighboring valid region + district queries work as expected.
        met = run_cli(["metrics", "--level", "district", "--region", "Waikato", "--district", "Hamilton", "--json"])
        self.assertEqual([r["name"] for r in met["records"]], ["Hamilton"])

        summ = run_cli(["summary", "--level", "district", "--region", "Waikato", "--district", "Hamilton", "--json"])
        self.assertEqual([r["name"] for r in summ["records"]], ["Hamilton"])

        ch = run_cli(["chargers", "--region", "Waikato", "--district", "Hamilton", "--json"])
        self.assertEqual(ch["count"], 1)
        self.assertEqual(ch["records"][0]["district"], "Hamilton")

    def test_as_float_rejects_non_finite_and_preserves_zero(self):
        for bad in ("nan", "NaN", "-nan", "inf", "-inf", "Infinity", "-Infinity", float("nan"), float("inf"), float("-inf")):
            self.assertIsNone(cli.as_float(bad), f"as_float({bad!r}) should be None")
            self.assertIsNone(cli.as_int(bad), f"as_int({bad!r}) should be None")

        # Neighboring valid floats including 0 and 0.0.
        self.assertEqual(cli.as_float("0"), 0.0)
        self.assertEqual(cli.as_float("0.0"), 0.0)
        self.assertEqual(cli.as_float(0), 0.0)
        self.assertEqual(cli.as_float(0.0), 0.0)
        self.assertEqual(cli.as_float("50.5"), 50.5)
        self.assertEqual(cli.as_float("-36.85"), -36.85)
        self.assertEqual(cli.as_float("1,234.5"), 1234.5)
        self.assertEqual(cli.as_int(0), 0)
        self.assertEqual(cli.fmt_int(0), "0")
        self.assertEqual(cli.fmt_float(0.0), "0")

        # End-to-end strict JSON parsing on CSV containing nan/inf values.
        csv_nan = (
            "UnitId,EVSEs (Charge Points),SiteId,Owner,Operator,DateFirstOperational,Current,KwRated,Address,Latitude,Longitude,Locality,Region,District,Connectors\n"
            "U-NAN,1,SiteN,Own,Op,,DC,nan,Addr,inf,-inf,Auckland,Auckland,Auckland,[]\n"
        )
        data = run_cli(["chargers", "--json"], {"chargers": csv_nan})
        row = data["records"][0]
        self.assertIsNone(row["kw_rated"])
        self.assertIsNone(row["latitude"])
        self.assertIsNone(row["longitude"])

        # emit must enforce allow_nan=False.
        with self.assertRaises(ValueError), contextlib.redirect_stdout(io.StringIO()):
            cli.emit({"bad": float("nan")}, True, lambda _: None)

    def test_datasets_fails_closed_on_malformed_ckan_json(self):
        bad_payloads = [
            [],
            "not-an-object",
            {"success": False, "result": {}},
            {"success": True, "result": None},
            {"success": True, "result": []},
            {"success": True, "result": {"resources": "not-a-list"}},
            {"success": True, "result": {"resources": ["not-a-dict"]}},
        ]
        for bad in bad_payloads:
            err = io.StringIO()
            rc = 0
            with patch.object(cli.nzfetch, "fetch_json", return_value=bad), contextlib.redirect_stderr(err):
                try:
                    cli.main(["datasets", "--json"])
                except SystemExit as exc:
                    rc = exc.code if isinstance(exc.code, int) else 1
            self.assertEqual(rc, 1, f"datasets with {bad!r} should exit 1, got {rc}")
            self.assertTrue(err.getvalue().strip())

        # Valid CKAN response succeeds.
        good = {
            "success": True,
            "result": {
                "name": "public-ev-chargers",
                "title": "Public EV Chargers",
                "metadata_modified": "2026-11-07T00:00:00",
                "frequency_of_update": "monthly",
                "notes": "EECA dataset",
                "resources": [{"name": "Public EV chargers", "format": "CSV", "url": "https://www.eeca.govt.nz/a.csv"}],
            },
        }
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_json", return_value=good), contextlib.redirect_stdout(out):
            cli.main(["datasets", "--json"])
        parsed = json.loads(out.getvalue())
        self.assertEqual(parsed["status"], "ok")
        self.assertEqual(len(parsed["resources"]), 1)


def main() -> int:
    loader = unittest.defaultTestLoader
    suite = unittest.TestSuite([loader.loadTestsFromTestCase(CsvSchema), loader.loadTestsFromTestCase(CliBehavior)])
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
