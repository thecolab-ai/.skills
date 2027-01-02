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


SAMPLE = ("permits", "--region", "waikato")
PERMITS, OIL = cli.LAYERS["permits", "minerals"], cli.LAYERS["permits", "petroleum"]


class Fixtures(Case):
    def test_regression(self):
        def damaged(layers):
            rows = layers[PERMITS]["records"]
            del rows[0]["Operation_Name"]
            rows[1]["Minerals"] = 42
            rows.append(rows[2].copy())
            rows.append(None)

        rows, meta = self.rows("permits", change=damaged)
        self.assertEqual(len(rows), 21)
        self.assertTrue(meta["partial"])
        self.assertIn("repeated", str(meta["not_available"]))
        self.assertIn("Minerals", str(meta["not_available"]))
        _, meta = self.rows("lookup", "99999", change=damaged)
        self.assertNotIn("not a current permit", meta["note"])
        self.refused("permits", "--name", "!!!")
        self.assertEqual(self.run_cli("permits", change=lambda l: l[PERMITS].update(reply={"error": {"code": 429}}))[0], 4)
        html = (FIXTURES / "land-available.html").read_text(encoding="utf-8")
        for bad in (html.replace("<th>Permit ID</th>", "<th>Old number</th>"), html.rsplit("</table>", 1)[0]):
            self.assertEqual(self.run_cli("relinquished", change=lambda l: l.update(html=bad))[0], 6)
        for flag in (True, False):
            self.assertEqual(self.run_cli("relinquished", as_json=flag, fail=cli.nzfetch.Blocked("challenge"))[0], 4)

    def ids(self, *argv, **kw):
        rows, meta = self.rows(*argv, **kw)
        return [r.get("application_id") or r["permit_number"] for r in rows], meta

    def test_petroleum_permit(self):
        rows, meta = self.rows("permits", "--region", "taranaki", "--commodity", "petroleum")
        self.assertEqual({k: rows[0][k] for k in ("permit_number", "operation_name", "area", "area_unit", "granted", "expires", "follows_permit")},
                         {"permit_number": "61528", "operation_name": "Puka", "area": 19.077, "area_unit": "km2", "granted": "2026-08-13",
                          "expires": "2036-08-12", "follows_permit": "51153"})
        self.assertIn("60403, 61038", meta["not_available"][0])  # no region recorded, so they may belong here
        self.assertTrue(meta["partial"])

    def test_no_owner_names(self):
        self.assertFalse(any(word in key.lower() for rows in LAYERS.values() for r in rows["records"] for key in r for word in ("owner", "operator")))
        self.rows(*SAMPLE)
        self.assertFalse(any("Owner" in a["outFields"] or "Operator" in a["outFields"] or a["outFields"] == "*" for a in ASKED))

    def test_status_and_passed_expiry(self):
        ids, meta = self.ids("permits", "--status", "extension pending")
        self.assertEqual(set(ids), {"41934", "51150"})
        self.assertEqual(meta["by_status"], {"Extension Pending": 2})
        (row,), _ = self.rows("permits", "--name", "clutha")
        self.assertEqual((row["expires"], row["expiry_date_passed"], row["status"]), ("2021-08-17", True, "Extension Pending"))

    def test_expiry_filter_names_the_permit_without_a_date(self):
        ids, meta = self.ids("permits", "--region", "otago", "--expires-by", "2026-12-31")
        self.assertEqual(ids, ["41934", "57108"])
        self.assertIn("42033", meta["not_available"][0])

    def test_minerals(self):
        ids, meta = self.ids("applications", "--mineral", "gold")
        self.assertIn("61785.01", ids)
        self.assertIn("61768.01", meta["broad_permits"])
        ids, meta = self.ids("permits", "--mineral", "gas")
        self.assertIn("38150", ids)
        self.assertNotIn("partial", meta)  # a coal licence with no mineral named is not a possible gas permit
        self.assertIn("3715301", self.ids("permits", "--mineral", "gold", "--region", "waikato")[1]["not_available"][0])

    def test_coal_includes_qualified_register_values(self):
        def add_coal(layers):
            records = layers[PERMITS]["records"]
            records.extend([
                dict(records[0], Permit_Number="99991", Operation_Name="Example Opencast", Minerals="Coal - Opencast"),
                dict(records[0], Permit_Number="99992", Operation_Name="Example Underground", Minerals="Coal - Underground"),
            ])

        ids, meta = self.ids("permits", "--mineral", "coal", change=add_coal)
        self.assertEqual(set(ids), {"52661", "99991", "99992"})
        self.assertEqual(meta["filters"]["mineral"], ["Coal", "Coal - Opencast", "Coal - Underground"])

    def test_place(self):
        ids, _ = self.ids("permits", "--near", "-37.39,175.84", "--km", "5")
        self.assertEqual(set(ids), {"41808", "60541", "61021", "61170", "61229"})
        spatial = [a for a in ASKED if "geometry" in a]
        self.assertEqual((spatial[0]["geometry"], spatial[0]["distance"], spatial[0]["inSR"]), ("175.84,-37.39", "5", "4326"))
        self.assertEqual(self.ids("permits", "--bbox", "175.8,-37.4,175.9,-37.34")[0], ids)
        rows, meta = self.rows("applications", "--near=-37.39,175.84")
        self.assertEqual((rows, meta["total"]), ([], 0))

    def test_outlines(self):
        code, text = self.run_cli("lookup", "41808", "--format", "geojson", as_json=False)
        data = json.loads(text)
        self.assertEqual((code, data["type"], data["features"][0]["properties"]["permit_number"]), (0, "FeatureCollection", "41808"))
        lon, lat = (lambda c: c[0] if isinstance(c[0][0], (int, float)) else c[0][0])(data["features"][0]["geometry"]["coordinates"])
        self.assertTrue(170 < lon < 180 and -40 < lat < -36)
        data = json.loads(self.run_cli("lookup", "61528", "--format", "geojson", as_json=False)[1])
        self.assertIsNone(data["features"][0]["geometry"])
        self.assertIn("no outline returned for 61528", data["meta"]["not_available"][0])

    def test_lookup(self):
        rows, _ = self.rows("lookup", "57108")
        self.assertEqual([(r["matched_on"], r["record"]) for r in rows], [("number", "current permit"), ("follows_permit", "application")])
        rows, meta = self.rows("lookup", "99999")
        self.assertEqual(rows, [])
        self.assertIn("not a current permit", meta["note"])
        self.assertEqual(self.rows("lookup", "61334.01")[0][0]["permit_number"], "61334")

    def test_paging(self):
        everything, meta = self.ids("permits", page_size=5)
        self.assertEqual((len(everything), meta["total"]), (21, 21))
        first, meta = self.ids("permits", "--limit", "8")
        self.assertEqual(meta["next_offset"], 8)
        self.assertEqual(first + self.ids("permits", "--limit", "13", "--offset", "8")[0], everything)
        self.refused("permits", "--offset", "500", has="past the last")

    def test_real_region_with_nothing_is_an_empty_answer(self):
        rows, meta = self.rows("permits", "--region", "gisborne", "--commodity", "minerals")
        self.assertEqual((rows, meta["total"]), ([], 0))
        code, text = self.run_cli("permits", "--region", "gisborne", as_json=False)
        self.assertIn("0 found", text)

    def test_bad_input(self):
        for argv in (("permits", "--region", "atlantis"), ("permits", "--mineral", "kryptonite"), ("permits", "--type", "parking"), ("permits", "--status", "happy"),
                     ("permits", "--expires-by", "2026-02-30"), ("permits", "--expires-by", "bad"), ("permits", "--near", "175.84,-37.39"), ("permits", "--near", "x"),
                     ("permits", "--km", "5"), ("permits", "--near", "-37,175", "--bbox", "175,-38,176,-37"), ("permits", "--limit", "0"),
                     ("permits", "--bbox", "176,-38,175,-37"), ("permits", "--region", ""), ("lookup", "Waihi"), ("lookup", "1' OR 1=1"), ("applications", "--expires-by", "2027-01-01")):
            self.refused(*argv)

    def test_odd_records_do_not_lose_the_rest(self):
        def odd(layers):
            records = layers[PERMITS]["records"]
            records.append(None)
            records.append({**records[0], "Permit_Number": None})
            next(r for r in records if r and r["Permit_Number"] == "41808").update(Permit_Expiry_Date="soon", Permit_Area="about 3", Permit_Area_Unit="acres")

        rows, meta = self.rows(*SAMPLE, change=odd)
        row = next(r for r in rows if r["permit_number"] == "41808")
        self.assertEqual((row["expires"], row["expiry_date_passed"], row["area"], row["area_unit"]), (None, None, None, "acres"))
        self.assertTrue(any("2 records without" in m for m in meta["not_available"]) and any("41808 Permit_Expiry_Date" in m for m in meta["not_available"]))

    def test_empty_or_old_register(self):
        self.assertEqual(self.run_cli(*SAMPLE, change=lambda layers: layers[PERMITS].update(records=[]))[0], 6)
        self.assertEqual(self.rows("applications", "--commodity", "petroleum", change=lambda layers: [v.update(records=[]) for v in layers.values()])[0], [])

        def old(layers):
            for r in layers[PERMITS]["records"]:
                r["Permit_Status_Date"] = 1500000000000

        self.assertTrue(self.rows(*SAMPLE, change=old)[1]["warnings"][0].startswith("STALE"))

    def test_relinquished_land(self):
        rows, meta = self.rows("relinquished")
        self.assertEqual((len(rows), rows[1]["permit_number"], rows[1]["reason"], rows[1]["relinquished"], rows[1]["area"]),
                         (4, "60870", "Full surrender", "2026-11-06", "42.017 ha"))
        self.assertEqual((meta["latest_data"], meta["next_round"], meta["page_updated"]), ("2026-12-18", "2027-01-29", "2026-12-18"))
        html = (FIXTURES / "land-available.html").read_text(encoding="utf-8")
        contest = html.replace("<td style=\"width: 32.2136%;\">None</td>", "<td>NAA-9</td>")
        self.assertEqual(self.rows("relinquished", change=lambda layers: layers.update(html=contest))[0][-1]["contest_id"], "NAA-9")
        broken = html.replace("<td>60870</td>", "")
        rows, meta = self.rows("relinquished", change=lambda layers: layers.update(html=broken))
        self.assertEqual((len(rows), meta["partial"]), (3, True))
        for bad in ("<html>maintenance</html>", html.replace("Relinquish date", "When")):
            self.assertEqual(self.run_cli("relinquished", change=lambda layers, b=bad: layers.update(html=b))[0], 6)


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
