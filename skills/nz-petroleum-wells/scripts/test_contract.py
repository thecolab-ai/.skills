#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus offline checks on data cut from the source files."""
import contextlib
import copy
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qsl, urlsplit

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402

FIXTURES = SKILL / "tests/fixtures"
LAYERS = json.loads((FIXTURES / "layers.json").read_text(encoding="utf-8"))
ASKED = []


class Case(unittest.TestCase):
    def run_cli(self, *argv, change=None, fail=None, as_json=True, page_size=2000):
        """Run the command on the fixtures. `change` edits a copy of the layers first; `fail` is raised instead of an answer."""
        layers = copy.deepcopy(LAYERS)
        if change:
            change(layers)
        ASKED.clear()

        def fetch(url, **_):
            if fail:
                raise fail
            parts = urlsplit(url)
            asked = dict(parse_qsl(parts.query))
            ASKED.append(asked)
            layer = layers[parts.path.split("/Public/")[1].removesuffix("/query")]
            if "reply" in layer:
                return layer["reply"]
            if asked["f"] == "geojson":
                return {"type": "FeatureCollection", "features": [f for f in layer["outlines"] if any(f"'{v}'" in asked["where"] for v in f["properties"].values())]}
            records = [r for r in layer["records"] if "geometry" not in asked or (r or {}).get(layer["key"]) in layer["in_area"]]
            start = int(asked["resultOffset"])
            cut = records[start:start + page_size]
            wanted = asked["outFields"].split(",")
            return {"features": [{"attributes": r and {k: v for k, v in r.items() if k in wanted}} for r in cut],
                    **({"exceededTransferLimit": True} if start + page_size < len(records) else {})}

        def fetch_bytes(url, **_):
            if fail:
                raise fail
            return (layers.get("html") or (FIXTURES / "land-available.html").read_text(encoding="utf-8")).encode(), {}, url

        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_json", fetch), mock.patch.object(cli.nzfetch, "fetch_bytes", fetch_bytes), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main([*argv, *(["--json"] if as_json else [])])
        if not as_json:
            return code, out.getvalue() + err.getvalue()
        payload = json.loads(out.getvalue())
        self.assertNotIn("status", payload)
        self.assertTrue(payload["meta"]["source_url"].startswith("https://") and payload["meta"]["retrieved_at"].endswith("Z"))
        if code:
            self.assertEqual((payload["results"], payload["error"]["code"]), ([], code))
        return code, payload

    def rows(self, *argv, **kw):
        code, payload = self.run_cli(*argv, **kw)
        self.assertEqual(code, 0, payload)
        return payload["results"], payload["meta"]

    def refused(self, *argv, has="", **kw):
        code, payload = self.run_cli(*argv, **kw)
        self.assertEqual(code, 2, (argv, payload))
        self.assertIn(has, payload["error"]["message"])

    def test_blocked_down_limited_or_moved(self):
        gone = cli.nzfetch.FetchError("HTTP 404")
        gone.status = 404
        for error, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5), (gone, 6),
                            (cli.nzfetch.UnexpectedReply("not JSON"), 6), (cli.nzfetch.WrongPage("redirected"), 6)):
            self.assertEqual(self.run_cli(*SAMPLE, fail=error)[0], code)
        payload = self.run_cli(*SAMPLE, fail=cli.nzfetch.RateLimited("slow down", retry_after="60"))[1]
        self.assertEqual((payload["error"]["code"], payload["error"]["retry_after"]), (4, "60"))

    def test_changed_layer_is_an_error(self):
        def reply(payload):
            return lambda layers: [layer.update(reply=payload) for layer in layers.values()]

        for payload, code in (([], 6), ({}, 6), ({"features": None}, 6), ({"features": [{"attributes": {"X": 1}}]}, 6),
                              ({"features": [], "exceededTransferLimit": True}, 6), ({"error": {"code": 400, "message": "no such field"}}, 6),
                              ({"error": {"code": 500, "message": "busy"}}, 5), ({"error": {"code": 499, "message": "token required"}}, 4)):
            self.assertEqual(self.run_cli(*SAMPLE, change=reply(payload))[0], code, payload)

    def test_text_answer_names_source_and_dates(self):
        code, text = self.run_cli(*SAMPLE, as_json=False)
        self.assertEqual(code, 0, text)
        for part in (cli.PAGE, "retrieved 20", "Newest "):
            self.assertIn(part, text)


SAMPLE = ("wells", "--name", "Mangahewa")


class Fixtures(Case):
    def test_regression(self):
        def multiple(layers):
            for row, permits in zip(layers[cli.REPORTS]["records"], ("38612 , 38613", "51000 & 38612", "38612  41520", "386120", "38910 ,...")):
                row.update(Permit=permits, Start_Date=1664107200000, End_Date=1664020800000)

        rows, meta = self.rows("reports", "--permit", "38612", change=multiple, page_size=2)
        self.assertEqual(len(rows), 3)
        self.assertIn("before", rows[0]["check"])
        self.assertTrue(meta["partial"])
        self.assertIn("permit", str(meta["not_available"]))
        self.assertEqual(rows[0]["started"], "2022-09-25")
        self.assertIn("before", self.run_cli("reports", "--permit", "38612", change=multiple, as_json=False)[1])

        def damaged(layers):
            rows = layers[cli.WELLS]["records"]
            del rows[0]["Prospect_Field"]
            rows.append(rows[1].copy())
            next(r for r in rows if r["Title"] == "Maui-1").update(Longitude=999, Total_Depth_Public=float("inf"))

        rows, meta = self.rows("wells", "--name", "Maui-1", change=damaged)
        self.assertTrue(meta["partial"])
        self.assertIn("repeated", str(meta["not_available"]))
        self.assertIsNone(rows[0]["longitude"])
        self.assertIsNone(rows[0]["total_depth_m"])
        self.assertEqual(self.run_cli("wells", change=lambda l: l[cli.WELLS].update(reply={"error": {"code": 429}}))[0], 4)

    def names(self, *argv, **kw):
        rows, meta = self.rows(*argv, **kw)
        return [r["well"] for r in rows], meta

    def test_field_or_well_name(self):
        rows, meta = self.rows(*SAMPLE)
        self.assertEqual([r["well"] for r in rows], ["Mangahewa-41", "Mangahewa-30", "Mangahewa-28", "Mangahewa-1"])
        self.assertIsNone(rows[-1]["field"])  # found by its own name, as most records have no field
        self.assertEqual((rows[1]["total_depth_m"], rows[1]["status"], rows[1]["result"], rows[1]["permit"]), (4456, "producing", "gas/condensate", "38150"))
        self.assertIn("38705 (2)", meta["same_permits"])
        self.assertEqual(self.names("wells", "--field", "Maui-1")[0], ["Maui-1"])
        self.assertEqual(self.names("wells", "--name", "Atlantis")[0], [])

    def test_closed_well_is_unknown_not_dry_or_zero(self):
        (row,), meta = self.rows("wells", "--name", "Mangahewa-41")
        self.assertEqual((row["details_public"], row["total_depth_m"], row["status"], row["result"]), (False, None, None, None))
        self.assertEqual((row["drilling_started"], row["drilling_ended"], row["placeholder_dates"]), ("2026-12-01", None, ["drilling_ended"]))
        self.assertIn("does not mean dry", meta["withheld"])
        names, meta = self.names("wells", "--result", "dry")
        self.assertIn("Tawhaki-1", names)
        self.assertNotIn("Mangahewa-41", names)
        self.assertIn("Mangahewa-41", meta["not_available"][0])

    def test_dates_are_the_utc_calendar_date(self):
        (row,), _ = self.rows("wells", "--name", "Mangahewa-30")
        self.assertEqual((row["drilling_started"], row["drilling_ended"], row["rig_released"]), ("2019-07-27", "2019-08-11", "2019-08-26"))
        (row,), _ = self.rows("reports", "--title", "Turning Ray")
        self.assertEqual((row["report_id"], row["ended"]), ("PR7523", "2025-11-30"))

    def test_odd_values_are_flagged(self):
        self.assertIn("future", self.rows("wells", "--name", "MB-01A")[0][0]["check"])
        self.assertIn("before the start", self.rows("wells", "--name", "Tariki-5A")[0][0]["check"])
        (row,), _ = self.rows("wells", "--name", "Arahura-1")
        self.assertIsNone(row["total_depth_m"])
        self.assertIn("recorded as 0", row["check"])

    def test_filters_and_order(self):
        self.assertEqual(self.names("wells", "--sort", "deepest", "--limit", "1")[0], ["MN1P4"])
        self.assertEqual(set(self.names("wells", "--open", "no")[0]), {"Mangahewa-41", "Turangi-23", "Tariki-5A", "MB-01A"})
        self.assertEqual(self.names("wells", "--permit", "381012")[1]["filters"], {"permit": "381012"})
        self.assertEqual(self.names("wells", "--since", "2026-01-01")[0], ["Mangahewa-41", "Turangi-23"])
        self.assertIn("Samuel Syndicate-9", self.names("wells", "--since", "2026-01-01")[1]["not_available"][0])
        self.assertEqual(self.names("wells", "--name", "mangahewa", "--sort", "name")[0], ["Mangahewa-1", "Mangahewa-28", "Mangahewa-30", "Mangahewa-41"])

    def test_place_and_points(self):
        names, _ = self.names("wells", "--near", "-39.066,174.313", "--km", "3")
        self.assertEqual(names, ["Mangahewa-41", "Mangahewa-30", "Mangahewa-1"])
        data = json.loads(self.run_cli("wells", "--name", "Maui-1", "--format", "geojson", as_json=False)[1])
        self.assertEqual(data["features"][0]["geometry"]["coordinates"], [173.31009167, -39.66925556])

    def test_reports(self):
        rows, meta = self.rows("reports", "--region", "taranaki")
        self.assertEqual([r["report_id"] for r in rows][:3], ["PR7524", "PR7466", "PR7523"])
        self.assertIn("not when the report was", meta["caution"])
        self.assertEqual([r["report_id"] for r in self.rows("reports", "--type", "relinquishment")[0]], ["PR7466"])
        self.assertTrue(all(r["ended"] is None for r in self.rows("reports")[0][-3:]))
        self.assertEqual(self.rows("reports", "--permit", "99999")[0], [])

    def test_paging(self):
        names, meta = self.names("wells", page_size=4)
        self.assertEqual((len(names), meta["total"]), (17, 17))
        self.assertEqual(self.names("wells", "--limit", "5", "--offset", "5")[0], names[5:10])
        self.assertEqual(self.names("wells", "--limit", "5")[1]["next_offset"], 5)

    def test_bad_input(self):
        for argv in (("wells", "--status", "exploding"), ("wells", "--result", "gold"), ("wells", "--purpose", "party"), ("wells", "--open", "maybe"),
                     ("wells", "--name", ""), ("wells", "--permit", "'; --"), ("wells", "--since", "2026"), ("wells", "--near", "174.3,-39"), ("wells", "--km", "3"),
                     ("wells", "--offset", "9999"), ("reports", "--region", "atlantis"), ("reports", "--type", "novel"), ("reports", "--bbox", "1,2,3,4")):
            self.refused(*argv)

    def test_no_people_named(self):
        self.rows("reports")
        self.assertFalse(any(word in a["outFields"] for a in ASKED for word in ("Author", "Operator", "Summary", "*")))

    def test_odd_records_do_not_lose_the_rest(self):
        def odd(layers):
            records = layers[cli.WELLS]["records"]
            records += [None, {**records[0], "Title": " "}]
            next(r for r in records if r and r["Title"] == "Maui-1").update(Latitude=None, Total_Depth_Public="deep", Start_Date="spring", Open_File=None)

        rows, meta = self.rows("wells", change=odd)
        self.assertEqual(len(rows), 17)
        row = next(r for r in rows if r["well"] == "Maui-1")
        self.assertEqual((row["latitude"], row["total_depth_m"], row["drilling_started"], row["details_public"]), (None,) * 4)
        self.assertTrue(any("2 records without" in m for m in meta["not_available"]) and any("Maui-1 Start_Date" in m for m in meta["not_available"]))

    def test_empty_or_old_catalogue(self):
        self.assertEqual(self.run_cli(*SAMPLE, change=lambda layers: layers[cli.WELLS].update(records=[]))[0], 6)

        def old(layers):
            for r in layers[cli.WELLS]["records"]:
                r["Start_Date"] = 1500000000000

        self.assertTrue(self.rows(*SAMPLE, change=old)[1]["warnings"][0].startswith("STALE"))


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Fixtures))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("source_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
