#!/usr/bin/env python3
"""Offline contract and parser tests for nz-fire-season."""
from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402

FIXTURE = json.loads((SKILL / "tests" / "fixtures" / "fenz-layers.json").read_text(encoding="utf-8"))
GLENTANNER = ("--lat", "-43.73", "--lon", "170.10")


class FireSeason(unittest.TestCase):
    def run_cli(self, *argv, zones=None, temporary=(), bans=None, **reply):
        """Run main() with the three FENZ layers replaced by fixture rows."""
        layers = {
            cli.ZONES_LAYER: FIXTURE["zones"] if zones is None else zones,
            cli.TEMPORARY_LAYER: list(temporary),
            cli.BAN_LAYER: FIXTURE["bans"] if bans is None else bans,
        }

        def fetch(url, **_kwargs):
            answer = layers[url.split("/query?")[0]]
            if isinstance(answer, Exception):
                raise answer
            return {"features": answer, **reply}

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=fetch), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def data(self, *argv, **layers):
        code, out, _ = self.run_cli(*argv, "--json", **layers)
        payload = json.loads(out)
        self.assertEqual(code, payload.get("error", {}).get("code", 0))
        return code, payload

    def changed(self, group, index=0, drop=None, **values):
        rows = json.loads(json.dumps(FIXTURE[group]))
        rows[index]["attributes"].update(values)
        if drop:
            del rows[index]["attributes"][drop]
        return rows

    def test_status_reports_season_and_a_ban_on_top_of_it(self):
        _, payload = self.data("status", *GLENTANNER, zones=FIXTURE["zones"][:1],
                               bans=[b for b in FIXTURE["bans"] if b["attributes"]["ZoneName"] == "Mackenzie Basin"])
        row = payload["results"][0]
        self.assertEqual((row["zones"][0]["zone"], row["zones"][0]["season"]), ("Mid-South Canterbury/Glentanner", "Restricted"))
        self.assertEqual(row["section_52_bans"][0]["not_allowed"], ["fireworks"])
        self.assertEqual(len(payload["meta"]["sources"]), 3)
        self.assertTrue(payload["meta"]["latest_data"].endswith("Z") and payload["meta"]["licence"])

    def test_staff_names_never_come_out(self):
        for argv in (("status", *GLENTANNER), ("zones",)):
            for extra in ((), ("--json",)):
                _, out, _ = self.run_cli(*argv, *extra)
                self.assertNotIn("EXAMPLE.STAFF", out)

    def test_ban_comment_with_a_passed_date_is_flagged_not_hidden(self):
        _, payload = self.data("restrictions", "--name", "central/otago")
        ban = payload["results"][0]
        self.assertIn("until 06:00 Saturday 19 December", ban["comment"])
        self.assertIn("check with FENZ", ban["comment_note"])
        self.assertIn("gas BBQs and heaters", ban["allowed"])

    def test_only_current_temporary_zones_are_reported(self):
        with mock.patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 22, tzinfo=timezone.utc)
            _, payload = self.data("status", *GLENTANNER, temporary=FIXTURE["temporary"])
        self.assertEqual([t["zone"] for t in payload["results"][0]["temporary_zones"]], ["RANGITATAHUTS"])

    def test_no_zone_is_unknown_not_open(self):
        code, payload = self.data("status", *GLENTANNER, zones=[], bans=[])
        self.assertEqual((code, payload["results"][0]["season"]), (0, "unknown"))
        _, out, _ = self.run_cli("status", *GLENTANNER, zones=[], bans=[])
        self.assertIn("Season unknown", out)
        self.assertNotIn("Open", out)

    def test_status_fails_when_any_layer_fails(self):
        failures = {"zones": (cli.nzfetch.FetchError("down"), 5), "bans": (cli.nzfetch.Blocked("403"), 4)}
        for layer, (error, expected) in failures.items():
            code, payload = self.data("status", *GLENTANNER, **{layer: error})
            self.assertEqual((code, payload["results"]), (expected, []))

    def test_changed_layers_fail_closed(self):
        cases = [
            {"zones": self.changed("zones", drop="SEASON")},
            {"zones": self.changed("zones", SEASON="Extreme")},
            {"zones": self.changed("zones", LAST_UPDATED="yesterday")},
            {"bans": self.changed("bans", drop="Fireworks")},
            {"bans": self.changed("bans", Fireworks=2)},
            {"bans": self.changed("bans", Section52=0)},
            {"exceededTransferLimit": True},
        ]
        for case in cases:
            with self.subTest(case=str(case)[:60]):
                self.assertEqual(self.data("status", *GLENTANNER, **case)[0], 6)

    def test_zone_filters_and_totals(self):
        _, payload = self.data("zones", "--season", "restricted")
        self.assertEqual((payload["meta"]["zones_published"], payload["meta"]["zones_matching"]), (5, 2))
        _, payload = self.data("zones", "--name", "Wānaka")
        self.assertEqual([z["zone"] for z in payload["results"]], ["Otago/Wanaka Islands"])
        self.assertIn("not towns", payload["meta"]["note"])

    def test_unknown_names_are_errors(self):
        for argv in (("zones", "--region", "Foo"), ("zones", "--name", "Atlantis"), ("zones", "--season", "closed"),
                     ("restrictions", "--name", "Atlantis"), ("status", "--lat", "170", "--lon", "-43"),
                     ("status", "--lat", "nan", "--lon", "170")):
            with self.subTest(argv=argv):
                self.assertEqual(self.data(*argv)[0], 2)

    def test_a_failure_cites_the_layer_that_failed(self):
        """Regression: a Section 52 failure cited the season layer, and a 503's retry time was dropped."""
        down = cli.nzfetch.FetchError("HTTP 503")
        down.status, down.retry_after = 503, "120"
        for case, layer in (({"bans": down}, cli.BAN_LAYER), ({"zones": down}, cli.ZONES_LAYER)):
            code, payload = self.data("status", *GLENTANNER, **case)
            self.assertEqual((code, payload["meta"]["source_url"], payload["error"]["retry_after"]), (5, layer, "120"))
            self.assertIn(cli.LAYERS[layer], payload["error"]["message"])
        self.assertIn("retry after: 120", self.run_cli("status", *GLENTANNER, bans=down)[2])
        code, payload = self.data("status", *GLENTANNER, bans=self.changed("bans", Fireworks=2))
        self.assertEqual((code, payload["meta"]["source_url"]), (6, cli.BAN_LAYER))

    def test_empty_zone_layer_is_an_error(self):
        self.assertEqual(self.data("zones", zones=[])[0], 6)


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(FireSeason))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("fire_season_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
