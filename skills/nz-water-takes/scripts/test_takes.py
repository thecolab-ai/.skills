#!/usr/bin/env python3
"""Offline tests. All rows are made up; no real consent data is stored here."""
import contextlib
import io
import json
import time
import unittest
import urllib.parse
from unittest import mock

import cli
import layers

NAME = "Zebulon Quackenbush Holdings"
POINTS = {"waikato": (-37.9, 175.6), "bay-of-plenty": (-37.8, 176.35), "canterbury": (-43.75, 171.75), "northland": (-35.4, 173.9)}
IDS = {"waikato": "AUTH100001.01.01", "bay-of-plenty": "RM20-0001-WT.01", "canterbury": "CRC100001", "northland": "AUT.000001.01.01"}
WORDS = {"ACTIVITYSUBTYPE": "Ground water take", "CURRENTSTATUS": "Current", "WATERUSEPRIMARY": "Agriculture", "WATERUSESECONDARY": "Irrigation",
         "Status": "Current", "ConsentType": "Surface Water Take", "SurfaceWaterBody": "Waiari Stream", "WaterManagementArea": "Tarawera", "HorticulturalIrrigationUse": "CHECKED",
         "ConsentStatus": "Issued - Active", "ActivityText": "Take Groundwater", "IrrigationOf": "Pasture", "IrrigationType": "Spray", "IrrigationTypeText": "Spray", "ReturnPeriodDays": "10", "consecDays": "10",
         "Type": "Ground Water Take", "CatgoryPurpose": "Irrigation - Pasture", "AllocationAnnualTakeperYear": "78400"}

REGION_NAMES = {"14": "Otago Region", "01": "Northland Region", "02": "Auckland Region", "03": "Waikato Region", "04": "Bay of Plenty Region", "13": "Canterbury Region", "99": "Area Outside Region"}


def normal_row(council, layer):
    row = {f: WORDS.get(f, 12.5) for f in cli.layers.take_fields(layer)}
    row[layer["id"]] = IDS[council]
    for field in (layer["commenced"], layer["expires"]):
        if field:
            row[field] = 2235427200000
    return row


class FakeService:
    """A map service holding rows per layer. It returns every field it has, even those not asked for."""

    def __init__(self, rows, *, geometry=None, edited=None, drop_field=None, count=None, page=1000, repeat=False, in_range=None, regions=None):
        self.regions, self.region_queries = regions, []  # region codes the place touches; by default its own council's
        self.in_range = in_range  # the reply when every point in range is counted
        self.rows, self.geometry, self.page, self.repeat = rows, geometry, page, repeat
        self.edited = time.time() * 1000 if edited is None else edited
        self.drop_field, self.count, self.asked = drop_field, count, []

    def __call__(self, url, **_):
        parsed = urllib.parse.urlparse(url)
        query = dict(urllib.parse.parse_qsl(parsed.query))
        base = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        if base == f"{layers.REGIONS}/query":
            at = tuple(map(float, reversed(query["geometry"].split(","))))
            codes = [layers.REGION_CODES[k] for k, v in POINTS.items() if v == at] if self.regions is None else self.regions
            self.region_queries.append(query)
            return {"features": [{"attributes": {"REGC2025_V1_00": c, "REGC2025_V1_00_NAME": REGION_NAMES[c]}} for c in codes]}
        rows = self.rows.get(base.removesuffix("/query"), [])
        if not base.endswith("/query"):
            spec = [x for group in (layers.TAKES, layers.ALLOCATION) for items in group.values() for x in items if x["url"] == base][0]
            names = layers.take_fields(spec) if "id" in spec else layers.allocation_fields(spec)
            fields = [{"name": "OBJECTID", "type": "esriFieldTypeOID"}] + [{"name": n, "type": "x"} for n in names if n != self.drop_field]
            return {"fields": fields, "editingInfo": {"lastEditDate": self.edited} if self.edited else None}
        if query["where"] == "1=1" and self.in_range is not None and query.get("returnCountOnly") == "true":
            return self.in_range
        if query.get("returnCountOnly") == "true":
            return {"count": len(rows) if self.count is None else self.count}
        self.asked.append(query["outFields"])
        start = 0 if self.repeat else int(query["resultOffset"])
        return {"features": [{"attributes": {"OBJECTID": start + i, **row}, "geometry": self.geometry or {"x": POINTS_LON[base.removesuffix("/query")], "y": -40}} for i, row in enumerate(rows[start:start + self.page])]}


POINTS_LON = {x["url"]: 175.0 for group in (layers.TAKES, layers.ALLOCATION) for items in group.values() for x in items}


def run(service, command, council, *extra, as_json=True):
    lat, lon = POINTS[council]
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=service), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([command, "--council", council, "--lat", str(lat), "--lon", str(lon), *extra, *(["--json"] if as_json else [])])
    return code, out.getvalue() + err.getvalue()


class LeftOut(unittest.TestCase):
    def test_points_left_out_are_all_counted(self):
        """Blank or new statuses match neither filter, so everything in range is counted instead."""
        [layer] = layers.TAKES["waikato"]
        service = FakeService({layer["url"]: [normal_row("waikato", layer)]}, in_range={"count": 4})
        code, text = run(service, "takes", "waikato")
        meta = json.loads(text)["meta"]
        self.assertEqual((code, meta["total"], meta["left_out_not_matched"]), (0, 1, 3))
        self.assertIn("3 points in range are not marked", " ".join(meta["warnings"]))
        for reply in ({}, {"count": None}, {"count": 0}):
            service = FakeService({layer["url"]: [normal_row("waikato", layer)]}, in_range=reply)
            self.assertEqual(run(service, "takes", "waikato")[0], 6, reply)


class Region(unittest.TestCase):
    def test_a_place_in_another_region_is_refused(self):
        """Regression: Tauranga with --council waikato is inside the rough box, and was told no takes are published."""
        for command in ("takes", "allocation"):
            for regions, words in ((["04"], "It is in: Bay of Plenty Region (--council bay-of-plenty)"), (["02"], "Auckland Region (not covered by this skill)"), ([], "not in any council"), (["99"], "not in any council")):
                code, text = run(FakeService({}, regions=regions), command, "waikato")
                self.assertEqual((code, json.loads(text)["results"]), (2, []))
                self.assertIn(words, json.loads(text)["error"]["message"])

    def test_a_far_point_is_told_its_council(self):
        """Regression: a rough box refused Oamaru, whose circle reaches Canterbury, and named no council for Christchurch."""
        with mock.patch.dict(POINTS, {"canterbury": (-45.101, 170.967), "waikato": (-43.532, 172.63)}):
            code, text = run(FakeService({}, regions=["14", "13"]), "takes", "canterbury", "--km", "25")
            self.assertEqual(code, 0, text)
            self.assertIn("INCOMPLETE: the search area also reaches Otago Region", text)
            code, text = run(FakeService({}, regions=["13"]), "takes", "waikato")
            self.assertEqual(code, 2)
            self.assertIn("It is in: Canterbury Region (--council canterbury)", text)

    def test_a_circle_over_a_boundary_says_only_one_part_is_shown(self):
        for as_json in (True, False):
            code, text = run(FakeService({}, regions=["04", "03", "02"]), "takes", "waikato", as_json=as_json)
            self.assertEqual(code, 0)
            self.assertIn("INCOMPLETE: the search area also reaches Auckland Region (not covered by this skill), Bay of Plenty Region (--council bay-of-plenty). Only Waikato Regional Council's part is shown.", text)
        inside = json.loads(run(FakeService({}), "takes", "waikato")[1])["meta"]
        self.assertEqual(inside["regions_in_range"], ["Waikato Region"])
        self.assertNotIn("INCOMPLETE", " ".join(inside["warnings"]))

    def test_the_area_checked_is_the_area_searched(self):
        for command, council, metres in (("takes", "waikato", "5000.0"), ("allocation", "waikato", None), ("allocation", "northland", "1000.0")):
            service = FakeService({})
            run(service, command, council)
            self.assertEqual([q.get("distance") for q in service.region_queries], [metres])

    def test_a_failed_boundary_check_is_said(self):
        """The takes are still worth having, but an empty list can no longer be called an answer."""
        for reply in (cli.nzfetch.FetchError("down"), cli.nzfetch.Blocked("wall"), {"error": {"code": 500}}, {}, {"features": [{"attributes": {}}]}, {"features": [], "exceededTransferLimit": True}):
            service = FakeService({})

            def answer(url, **options):
                if not url.startswith(layers.REGIONS):
                    return service(url, **options)
                if isinstance(reply, Exception):
                    raise reply
                return reply
            code, text = run(answer, "takes", "waikato")
            meta = json.loads(text)["meta"]
            self.assertEqual((code, meta["regions_in_range"]), (0, None))
            self.assertIn("could not check which council region", " ".join(meta["warnings"]))


class NoHolderNames(unittest.TestCase):
    def test_a_name_in_any_field_never_comes_out(self):
        """Put a person's name in every text field in turn, and in fields that were never requested."""
        checked = 0
        for council, specs in layers.TAKES.items():
            for layer in specs:
                fields = layers.take_fields(layer)
                for poisoned in [*fields, "ALL"]:
                    for value in (NAME, NAME.upper(), f"Irrigation - {NAME}", NAME.split()[1]):
                        row = normal_row(council, layer)
                        row.update({f: value for f in (fields if poisoned == "ALL" else [poisoned])})
                        row |= {"HolderName": NAME, "APPLICANT_OR_HOLDER": NAME, "AuthorisationName": NAME, "Purpose": NAME, "SiteAddress": NAME, "Location": NAME}
                        for extra in ((), ("--consent-numbers",)):
                            for as_json in (True, False):
                                service = FakeService({layer["url"]: [row]})
                                code, text = run(service, "takes", council, *extra, as_json=as_json)
                                self.assertEqual(code, 0, text)
                                for part in ("zebulon", "quackenbush", "holdings"):
                                    self.assertNotIn(part, text.lower(), f"{council} {poisoned} {extra}")
                                checked += 1
        self.assertGreater(checked, 500)

    def test_name_fields_are_never_requested(self):
        personal = {"HolderName", "APPLICANT_OR_HOLDER", "ACTIVITYDESCRIPTION", "ACTIVITYNAME", "AuthorisationName", "Purpose", "SiteAddress", "Location", "FileNo", "ECNumber",
                    "LINK", "FEATURE_NAME", "FEATURE_NOTE", "WaterUseDetailText", "EstComment", "MAXDAILY_COMMENT", "MAXANNUAL_COMMENT", "MAXRATE_COMMENT", "Comment"}
        for council, specs in layers.TAKES.items():
            for layer in specs:
                service = FakeService({layer["url"]: [normal_row(council, layer)]})
                run(service, "takes", council)
                self.assertTrue(service.asked)
                for asked in service.asked:
                    self.assertFalse(personal & set(asked.split(",")))
                    self.assertNotIn("*", asked)
        for specs in layers.ALLOCATION.values():
            for layer in specs:
                self.assertFalse(personal & set(layers.allocation_fields(layer)))

    def test_output_fields_are_a_fixed_list(self):
        allowed = {"council", "distance_km", "take_type", "water_body", "management_area", "status", "uses", "irrigation_method", "irrigated_area_ha", "maximum_rate",
                   "volumes", "commenced", "expires", "past_expiry_date", "notes", "source_url", "points_in_range"}
        for council, specs in layers.TAKES.items():
            service = FakeService({x["url"]: [normal_row(council, x)] for x in specs})
            [*rows] = json.loads(run(service, "takes", council)[1])["results"]
            self.assertTrue(rows)
            for row in rows:
                self.assertEqual(set(row), allowed)

    def test_error_text_does_not_repeat_the_source(self):
        code, text = run(lambda *a, **k: {"error": {"code": 400, "message": NAME}}, "takes", "waikato")
        self.assertEqual(code, 6)
        self.assertNotIn("Quackenbush", text)

    def test_consent_numbers_only_on_request(self):
        for council, specs in layers.TAKES.items():
            service = FakeService({x["url"]: [normal_row(council, x)] for x in specs})
            self.assertNotIn(IDS[council], run(service, "takes", council)[1])
            self.assertIn(IDS[council], run(service, "takes", council, "--consent-numbers")[1])


class Takes(unittest.TestCase):
    def one(self, council, index=0, **changes):
        layer = layers.TAKES[council][index]
        code, text = run(FakeService({layer["url"]: [normal_row(council, layer) | changes]}), "takes", council)
        self.assertEqual(code, 0, text)
        return json.loads(text)["results"][0]

    def test_published_and_common_units(self):
        rate = self.one("waikato", MAXRATEDERIVEDNET=0.0125)["maximum_rate"]
        self.assertEqual((rate["published"], rate["published_unit"], rate["common"], rate["common_unit"]), (0.0125, "m3/s", 12.5, "l/s"))
        [period, _] = self.one("canterbury", 1, MaxVolume=93312, ReturnPeriodDays="6")["volumes"]
        self.assertEqual((period["published_unit"], period["common"]), ("m3 per 6 days", 15552))
        annual = self.one("northland")["volumes"][1]
        self.assertEqual((annual["published"], annual["common_unit"]), (78400, "m3/year"))

    def test_missing_zero_and_impossible_figures(self):
        self.assertIsNone(self.one("waikato", MAXRATEDERIVEDNET=None)["maximum_rate"])
        for value in (0, -0.6945):
            rate = self.one("waikato", MAXRATEDERIVEDNET=value)["maximum_rate"]
            self.assertEqual((rate["published"], rate["common"]), (value, None))
            self.assertTrue(rate["note"])
        self.assertIsNone(self.one("canterbury", 1, MaxRate=791723)["maximum_rate"]["common"])
        self.assertIsNone(self.one("canterbury", 1, MaxVolume=500, ReturnPeriodDays="5184")["volumes"][0]["common"])

    def test_dates_in_both_layer_styles(self):
        self.assertEqual(self.one("canterbury", Expires=2235427200000)["expires"], "2040-11-02")
        self.assertEqual(self.one("bay-of-plenty", ExpiryDate=2014282800000)["expires"], "2033-10-31")
        self.assertTrue(self.one("canterbury", Expires=1130889600000)["past_expiry_date"])

    def test_one_consent_at_many_points_counts_once(self):
        layer = layers.TAKES["canterbury"][0]
        row = normal_row("canterbury", layer)
        payload = json.loads(run(FakeService({layer["url"]: [row, dict(row), row | {"ConsentNo": "CRC100002"}]}), "takes", "canterbury")[1])
        self.assertEqual((payload["meta"]["total"], payload["meta"]["points_read"], payload["results"][0]["points_in_range"]), (2, 3, 2))

    def test_every_page_is_read(self):
        layer = layers.TAKES["northland"][0]
        rows = [normal_row("northland", layer) | {"IRISID": f"AUT.{i:06d}.01.01"} for i in range(25)]
        payload = json.loads(run(FakeService({layer["url"]: rows}, page=10), "takes", "northland", "--limit", "5")[1])
        self.assertEqual((payload["meta"]["total"], payload["meta"]["returned"]), (25, 5))
        self.assertIn("Showing 5 of 25", payload["meta"]["warnings"][-1])

    def test_incomplete_or_changed_data_is_an_error(self):
        layer = layers.TAKES["northland"][0]
        rows = {layer["url"]: [normal_row("northland", layer) for _ in range(15)]}
        for service in (FakeService(rows, count=30), FakeService(rows, page=10, repeat=True), FakeService(rows, drop_field="nettake"), lambda *a, **k: [], lambda *a, **k: {"error": {"code": 500}}):
            code, text = run(service, "takes", "northland")
            self.assertEqual((code, json.loads(text)["results"]), (6, []))
        self.assertEqual(run(FakeService(rows, count=9999), "takes", "northland")[0], 2)

    def test_old_layer_is_flagged(self):
        for edited, expected in ((time.time() * 1000 - 40 * 86_400_000, "STALE"), (0, "does not say when")):
            payload = json.loads(run(FakeService({}, edited=edited), "takes", "waikato")[1])
            self.assertIn(expected, payload["meta"]["warnings"][0])

    def test_no_takes_is_said_plainly(self):
        code, text = run(FakeService({}), "takes", "waikato", as_json=False)
        self.assertEqual(code, 0)
        self.assertIn("Waikato Regional Council publishes no consented takes in range", text)


class Allocation(unittest.TestCase):
    def one(self, council, index, row, **kwargs):
        layer = layers.ALLOCATION[council][index]
        code, text = run(FakeService({layer["url"]: [row]}, **kwargs), "allocation", council)
        self.assertEqual(code, 0, text)
        return next(r for r in json.loads(text)["results"] if r["source_url"] == layer["url"])

    BOP = {"GW_ManagementUnit": "Test Unit", "AvailableAllocation_Mm3_y": 28.0, "AllocatedGW_Mm3_y": 7.0, "AllocationRemaining_Mm3_y": 21.0, "AllocatedGW_percent": 25.0}
    WAIKATO = {"AQUIFER": "Test Aquifer", "MANAGEMENT_LEVEL": 25000000, "SUM_TOT_M3S": 0.6231, "TOT_AVL_M3S": 0.1696}

    def test_units(self):
        row = self.one("bay-of-plenty", 0, self.BOP)
        self.assertEqual((row["state"], row["remaining"]["published"], row["remaining"]["common"]), ("published", 21.0, 21e6))
        row = self.one("waikato", 0, self.WAIKATO)
        self.assertEqual((row["state"], row["allocated"]["published_unit"], row["allocated"]["common_unit"]), ("published", "m3/s", "m3/year"))

    def test_missing_conflicting_and_over_allocated(self):
        for change in ({"AllocationRemaining_Mm3_y": None}, {"AllocationRemaining_Mm3_y": 27.0}, {"AllocatedGW_percent": 90.0}, {"AvailableAllocation_Mm3_y": -1}):
            self.assertEqual(self.one("bay-of-plenty", 0, self.BOP | change)["state"], "unknown", change)
        for left in (0, -7.0):
            over = {"AllocatedGW_Mm3_y": 35.0, "AllocationRemaining_Mm3_y": left, "AllocatedGW_percent": 125.0}
            self.assertEqual(self.one("bay-of-plenty", 0, self.BOP | over)["state"], "published")

    def test_river_reach_distance_and_conflict(self):
        line = {"paths": [[[173.9, -35.5], [173.9, -35.3]]]}
        row = {"MALF_ls": 13, "AllocationLimit_ls": 5.2, "Actual_Allocation_Remaining_ls": 0}
        reach = self.one("northland", 1, row, geometry=line)
        self.assertEqual((reach["state"], reach["distance_km"], reach["mean_annual_low_flow"]["published"]), ("published", 0.0, 13))
        self.assertEqual(self.one("northland", 1, row | {"Actual_Allocation_Remaining_ls": 9}, geometry=line)["state"], "unknown")

    def test_no_unit_or_no_figures_is_unknown(self):
        for council in ("waikato", "bay-of-plenty", "northland"):
            for row in json.loads(run(FakeService({}), "allocation", council)[1])["results"]:
                self.assertEqual(row["state"], "unknown")
        row = self.one("canterbury", 0, {"ZoneName": "Test Zone"})
        self.assertEqual((row["name"], row["state"]), ("Test Zone", "unknown"))


class CommandLine(unittest.TestCase):
    def test_bad_requests_send_nothing(self):
        for argv in (["takes", "--council", "otago", "--lat", "-45", "--lon", "170"], ["takes", "--council", "waikato", "--lat", "37.9", "--lon", "175.6"], ["takes", "--council", "waikato", "--lat", "-33.8", "--lon", "151.2"], ["takes", "--council", "waikato", "--lat", "nan", "--lon", "175"],
                     ["takes", "--council", "waikato", "--lat", "-37.9", "--lon", "175.6", "--km", "500"], ["takes", "--council", "waikato"]):
            with mock.patch.object(cli.nzfetch, "fetch_json", side_effect=AssertionError("no request expected")), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(cli.main([*argv, "--json"]), 2, argv)
            self.assertEqual(json.loads(out.getvalue())["error"]["type"], "invalid_input")

    def test_blocked_and_down(self):
        for error, code in ((cli.nzfetch.Blocked("wall"), 4), (cli.nzfetch.FetchError("down"), 5)):
            got, text = run(mock.Mock(side_effect=error), "takes", "waikato")
            self.assertEqual((got, json.loads(text)["results"]), (code, []))


if __name__ == "__main__":
    unittest.main()
