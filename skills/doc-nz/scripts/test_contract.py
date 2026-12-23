#!/usr/bin/env python3
"""Deterministic repository contract and regression tests for doc-nz."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import importlib.util
import io
import json
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES = SKILL_DIR / "tests" / "fixtures"
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import run_contract_test  # noqa: E402
import nzfetch  # noqa: E402

_spec = importlib.util.spec_from_file_location("doc_nz_cli", SKILL_DIR / "scripts" / "cli.py")
assert _spec and _spec.loader
cli = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = cli
_spec.loader.exec_module(cli)


GW_PAYLOAD = {
    "FutureBookingStartDate": "2026-11-01T00:00:00",
    "FutureBookingEndDate": "2027-04-30T00:00:00",
    "GWPlaceData": [
        {
            "PlaceId": 873,
            "Name": "Milford Track",
            "AllowWebBooking": True,
            "IsWebViewable": True,
            "IsAvailableForGreatwalk": True,
            "IsAvailableForFixedgreatwalk": True,
            "FixedGWMinNight": 3,
            "FixedGWMaxNight": 3,
            "Description": '<a href="https://www.doc.govt.nz/milfordtrack">DOC</a>',
        },
        {
            "PlaceId": 874,
            "Name": "Routeburn Track",
            "AllowWebBooking": True,
            "IsWebViewable": True,
            "IsAvailableForGreatwalk": True,
            "IsAvailableForFixedgreatwalk": False,
            "FixedGWMinNight": 0,
            "FixedGWMaxNight": 0,
            "Description": '<a href="https://www.doc.govt.nz/routeburntrack">DOC</a>',
        },
    ],
}

GW_META = {
    873: {
        "MinNoofNights": 3,
        "MaxNoofNights": 3,
        "IsAvailableForFixedGreatWalk": True,
        "IsDirectionVisible": False,
        "GWAccomodationData": [{"AccomodationId": 100, "AccomodationName": "Hut"}],
        "GWPlaceDirection": [{"PlaceDirectionId": 30, "PlaceDirectionName": "Glade Wharf - Sandfly Point", "PlaceDirectionType": 1}],
    },
    874: {
        "MinNoofNights": 1,
        "MaxNoofNights": 7,
        "IsAvailableForFixedGreatWalk": False,
        "IsDirectionVisible": True,
        "GWAccomodationData": [
            {"AccomodationId": 2860, "AccomodationName": "campsite"},
            {"AccomodationId": 2861, "AccomodationName": "Hut"},
        ],
        "GWPlaceDirection": [
            {"PlaceDirectionId": 31, "PlaceDirectionName": "Routeburn Shelter - The Divide", "PlaceDirectionType": 1},
            {"PlaceDirectionId": 32, "PlaceDirectionName": "The Divide - Routeburn Shelter", "PlaceDirectionType": 1},
        ],
    },
}


def fake_facilities(place, meta, start, nights, accommodation, direction):
    place_id = place["PlaceId"]
    acc_name = (accommodation.get("AccomodationName") or "").lower()
    if place_id == 873:
        facilities = [
            {
                "FacilityId": 2850,
                "FacilityName": "Clinton Hut",
                "FacilityCategory": "Hut",
                "FacilityType": "Hut",
                "MasterMaxOccupancy": 40,
                "IsAvailableForPatron": True,
                "IsAvailableForGroup": False,
                "GreatWalkFacilityDateData": [
                    {"ArrivalDate": "2026-11-01T00:00:00", "TotalAvailable": 4, "IsAvailable": True, "IsSeasonAvailable": True}
                ],
            }
        ]
    elif place_id == 874 and acc_name == "campsite":
        facilities = [
            {
                "FacilityId": 2860,
                "FacilityName": "Lake Mackenzie Campsite",
                "FacilityCategory": "Campsite",
                "FacilityType": "Campsite",
                "MasterMaxOccupancy": 20,
                "IsAvailableForPatron": True,
                "IsAvailableForGroup": False,
                "GreatWalkFacilityDateData": [
                    {"ArrivalDate": "2026-11-01T00:00:00", "TotalAvailable": 6, "IsAvailable": True, "IsSeasonAvailable": True}
                ],
            }
        ]
    else:
        facilities = [
            {
                "FacilityId": 2864,
                "FacilityName": "Routeburn Flats Hut",
                "FacilityCategory": "Hut",
                "FacilityType": "Hut",
                "MasterMaxOccupancy": 20,
                "IsAvailableForPatron": True,
                "IsAvailableForGroup": False,
                "GreatWalkFacilityDateData": [
                    {"ArrivalDate": "2026-11-01T00:00:00", "TotalAvailable": 2, "IsAvailable": True, "IsSeasonAvailable": True}
                ],
            }
        ]
    return {
        "GreatWalkFacilityHeaderData": [{"FullDate": "2026-11-01T00:00:00", "Day": 1, "Month": "Nov", "DayOfWeek": "Sun"}],
        "GreatWalkFacilityData": facilities,
    }


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def run_cli_json(argv: list[str]) -> dict:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.main(argv)
    return json.loads(out.getvalue())


class DocNzRegressionTests(unittest.TestCase):
    def test_attr_value_leading_boundary_and_neighbors(self):
        self.assertEqual(cli.attr_value('subtitle="wrong" title="right"', "title"), "right")
        self.assertEqual(cli.attr_value('alert-title="wrong" title="right"', "title"), "right")
        self.assertEqual(cli.attr_value(':title="wrong" title="right"', "title"), "right")
        self.assertIsNone(cli.attr_value('data_title="wrong"', "title"))
        self.assertIsNone(cli.attr_value('subtitle="wrong"', "title"))
        # Neighboring valid inputs
        self.assertEqual(cli.attr_value('title = "spaced value"', "title"), "spaced value")
        self.assertEqual(cli.attr_value("title = 'single quoted'", "title"), "single quoted")
        self.assertEqual(cli.attr_value("title=unquoted", "title"), "unquoted")
        self.assertEqual(cli.attr_value('id="0"title="Northland alerts"class="summary"', "title"), "Northland alerts")
        self.assertEqual(cli.attr_value('alert-title="Fiordland alerts"', "alert-title"), "Fiordland alerts")

    def test_night_bounds_zero_and_null_not_capped(self):
        self.assertEqual(
            cli.night_bounds({"MinNoofNights": 1, "MaxNoofNights": 0}, {"FixedGWMinNight": 0, "FixedGWMaxNight": 0}),
            (1, None, False),
        )
        self.assertEqual(
            cli.night_bounds({"MinNoofNights": None, "MaxNoofNights": None}, {}),
            (1, None, False),
        )
        self.assertEqual(
            cli.night_bounds({"MinNoofNights": 0, "MaxNoofNights": 0}, {}),
            (1, None, False),
        )
        args = argparse.Namespace(to_date=None, nights=3)
        self.assertEqual(
            cli.resolve_nights(args, {"MinNoofNights": 1, "MaxNoofNights": 0}, {"Name": "Routeburn Track"}, dt.date(2026, 11, 1)),
            3,
        )
        self.assertEqual(
            cli.resolve_nights_or_none(args, {"MinNoofNights": 1, "MaxNoofNights": None}, {"Name": "Routeburn Track"}, dt.date(2026, 11, 1)),
            3,
        )
        # Neighboring valid bounded inputs
        self.assertEqual(
            cli.night_bounds(
                {"MinNoofNights": 3, "MaxNoofNights": 3, "IsAvailableForFixedGreatWalk": True},
                {"FixedGWMinNight": 3, "FixedGWMaxNight": 3},
            ),
            (3, 3, True),
        )
        self.assertEqual(
            cli.night_bounds({"MinNoofNights": 2, "MaxNoofNights": 4}, {}),
            (2, 4, False),
        )
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.resolve_nights(
                argparse.Namespace(to_date=None, nights=5),
                {"MinNoofNights": 2, "MaxNoofNights": 4},
                {"Name": "Bounded Walk"},
                dt.date(2026, 11, 1),
            )
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.resolve_nights(
                argparse.Namespace(to_date=None, nights=1),
                {"MinNoofNights": 2, "MaxNoofNights": 4},
                {"Name": "Bounded Walk"},
                dt.date(2026, 11, 1),
            )

    def test_availability_facility_skips_incompatible_walks(self):
        with (
            patch.object(cli, "get_great_walk_payload", return_value=GW_PAYLOAD),
            patch.object(cli, "get_great_walk_meta", side_effect=lambda pid: GW_META[int(pid)]),
            patch.object(cli, "get_great_walk_facilities", side_effect=fake_facilities),
        ):
            # Milford Track (first) only has Hut; must skip Milford and find 2860 on Routeburn.
            data = run_cli_json(["availability", "2860", "--accommodation", "Campsite", "--from", "2026-11-01", "--json"])
            self.assertEqual(data["place"]["place_id"], 874)
            self.assertEqual(data["accommodation"]["name"], "campsite")
            self.assertEqual(data["facilities"][0]["facility_id"], 2860)

            # Milford Track (first) only has direction 30; must skip Milford and find 2860 on Routeburn direction 31.
            data_dir = run_cli_json(["availability", "2860", "--direction", "31", "--from", "2026-11-01", "--json"])
            self.assertEqual(data_dir["place"]["place_id"], 874)
            self.assertEqual(data_dir["direction"]["id"], 31)
            self.assertEqual(data_dir["facilities"][0]["facility_id"], 2860)

            # Both flags together
            data_both = run_cli_json(
                ["availability", "2860", "--accommodation", "Campsite", "--direction", "Routeburn Shelter", "--from", "2026-11-01", "--json"]
            )
            self.assertEqual(data_both["facilities"][0]["facility_id"], 2860)

            # Neighboring valid Great Walk query
            data_gw = run_cli_json(["availability", "Milford Track", "--from", "2026-11-01", "--nights", "3", "--json"])
            self.assertEqual(data_gw["place"]["place_id"], 873)
            self.assertEqual(data_gw["facilities"][0]["facility_id"], 2850)

            # Explicit invalid accommodation on named Great Walk still fails cleanly
            err = io.StringIO()
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as ctx:
                cli.main(["availability", "Milford Track", "--accommodation", "Campsite", "--from", "2026-11-01", "--nights", "3", "--json"])
            self.assertNotEqual(ctx.exception.code, 0)
            self.assertIn("unknown accommodation", err.getvalue())

            # Unknown facility id scans all walks cleanly and fails
            err2 = io.StringIO()
            with contextlib.redirect_stderr(err2), self.assertRaises(SystemExit) as ctx2:
                cli.main(["availability", "99999", "--accommodation", "Campsite", "--from", "2026-11-01", "--json"])
            self.assertNotEqual(ctx2.exception.code, 0)
            self.assertIn("could not find Great Walk facility id 99999", err2.getvalue())

    def test_html_fixtures_and_fail_closed(self):
        with patch.object(cli, "request_text", return_value=(read_fixture("alerts-index.html"), cli.ALERTS_INDEX)):
            regions = cli.fetch_alert_regions()
        self.assertEqual([r["title"] for r in regions], ["Fiordland alerts", "Canterbury alerts"])
        self.assertEqual([r["slug"] for r in regions], ["fiordland", "canterbury"])

        components = cli.parse_alert_components(read_fixture("region-alerts.html"))
        self.assertEqual(len(components), 1)
        self.assertEqual(components[0]["guid"], "3f657f9a-e0b8-4c71-a7f8-662c234cf444")
        self.assertEqual(components[0]["type"], "place")
        self.assertEqual(components[0]["title"], "Fiordland alerts")

        with (
            patch.object(cli, "request_text", return_value=(read_fixture("track-page.html"), "https://www.doc.govt.nz/routeburntrack")),
            patch.object(cli, "request_doc_json", return_value=[{"summary": "Bridge open", "description": "Track open."}]),
        ):
            summary = cli.summarize_doc_page("https://www.doc.govt.nz/routeburntrack")
        self.assertEqual(summary["name"], "Routeburn Track")
        self.assertIn("33 km alpine", summary["description"])
        self.assertEqual(summary["alert_groups"][0]["name"], "Routeburn alerts")

        # Fail closed on empty HTML
        with patch.object(nzfetch, "fetch_bytes", return_value=(b"   ", "text/html", cli.ALERTS_INDEX)):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_text(cli.ALERTS_INDEX)
            self.assertEqual(ctx.exception.code, 6)

        # Fail closed on error HTML for alert regions, region alerts, and track pages
        error_html = read_fixture("error-page.html")
        with patch.object(cli, "request_text", return_value=(error_html, cli.ALERTS_INDEX)):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.fetch_alert_regions()
            self.assertEqual(ctx.exception.code, 6)

        with patch.object(cli, "request_text", return_value=(error_html, "https://www.doc.govt.nz/routeburntrack")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.summarize_doc_page("https://www.doc.govt.nz/routeburntrack")
            self.assertEqual(ctx.exception.code, 6)

        with (
            patch.object(cli, "resolve_region", return_value={"name": "Fiordland", "title": "Fiordland alerts", "slug": "fiordland", "url": "https://www.doc.govt.nz/parks-and-recreation/places-to-go/fiordland/alerts/"}),
            patch.object(cli, "request_text", return_value=(error_html, "https://www.doc.govt.nz/parks-and-recreation/places-to-go/fiordland/alerts/")),
        ):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.main(["alerts", "--region", "fiordland", "--json"])
            self.assertEqual(ctx.exception.code, 6)

        # Fail closed on malformed JSON response shapes
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            cli.normalize_alert_groups({"error": "bad gateway"}, title="Test")
        self.assertEqual(ctx.exception.code, 6)

        with patch.object(cli, "request_booking_json", return_value={"error": "maintenance"}):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.get_great_walk_payload()
            self.assertEqual(ctx.exception.code, 6)

    def test_non_finite_numbers_rejected(self):
        self.assertIsNone(cli.int_or_none(True))
        self.assertIsNone(cli.int_or_none(float("inf")))
        self.assertIsNone(cli.int_or_none(float("nan")))

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            cli.emit({"value": float("nan")}, True, lambda _d: None)
        self.assertEqual(ctx.exception.code, 6)

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            cli.emit({"value": float("inf")}, True, lambda _d: None)
        self.assertEqual(ctx.exception.code, 6)

        with patch.object(cli.json_reply, "fetch_json", return_value={"GWPlaceData": [{"Latitude": float("nan")}]}):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 6)

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            cli.normalize_great_walk({"PlaceId": 1, "Name": "Bad", "Latitude": float("nan")})
        self.assertEqual(ctx.exception.code, 6)

    def test_blocked_and_outage_exit_codes(self):
        with patch.object(cli.json_reply, "fetch_json", side_effect=nzfetch.Blocked("blocked")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 4)

        with patch.object(cli.json_reply, "fetch_json", side_effect=nzfetch.RateLimited("429")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_doc_json("alerts/guid/123")
            self.assertEqual(ctx.exception.code, 4)

        with patch.object(cli.json_reply, "fetch_json", side_effect=nzfetch.FetchError("HTTP 503 from upstream")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 5)

        with patch.object(cli.json_reply, "fetch_json", side_effect=nzfetch.FetchError("invalid JSON from upstream: Expecting value")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 6)

    def test_both_live_alert_index_variants_list_regions(self):
        """DOC serves two versions of the index; the old parser failed on variant A."""
        want = [
            (slug, f"https://www.doc.govt.nz/parks-and-recreation/places-to-go/{slug}/alerts/")
            for slug in ("northland", "coromandel", "fiordland")
        ]
        for variant in ("a", "b"):
            with self.subTest(variant=variant), contextlib.redirect_stderr(io.StringIO()):
                regions = cli.parse_alert_regions(read_fixture(f"alerts-index-variant-{variant}.html"))
                self.assertEqual([(r["slug"], r["url"]) for r in regions], want)
                self.assertEqual(regions[1]["title"], "Coromandel alerts")
                self.assertEqual(regions[1]["name"], "Coromandel")

    def test_region_alerts_fail_closed_and_report_everything(self):
        region = {"name": "Fiordland", "title": "Fiordland alerts", "slug": "fiordland", "url": "https://www.doc.govt.nz/parks-and-recreation/places-to-go/fiordland/alerts/"}
        group = {"name": "Hut", "staticLink": "/x/", "alerts": [{"summary": "Closed", "description": ""}], "isGeneral": False}

        def run(payload, page="region-alerts.html", url=region["url"], argv=()):
            with (
                patch.object(cli, "resolve_region", return_value=region),
                patch.object(cli, "request_text", return_value=(read_fixture(page), url)),
                patch.object(cli, "request_doc_json", return_value=payload),
                contextlib.redirect_stderr(io.StringIO()),
            ):
                return run_cli_json(["alerts", "--region", "fiordland", "--json", *argv])

        # The old default showed 20 groups and counted only those alerts.
        data = run([group] * 25)
        self.assertEqual((data["returned_groups"], data["total_alerts"], data["truncated"]), (25, 25, False))
        self.assertTrue(run([group] * 25, argv=("--limit", "5"))["truncated"])
        self.assertEqual(run([])["total_alerts"], 0)
        for bad in ([{"name": "Hut", "alerts": None}], [group, {"name": "Hut"}], [{"title": "renamed field"}], [{**group, "alerts": [{"text": "x"}]}], ["x"], {}):
            with self.subTest(bad=bad), self.assertRaises(SystemExit) as ctx, contextlib.redirect_stdout(io.StringIO()):
                run(bad)
            self.assertEqual(ctx.exception.code, 6)
        # No alerts component, or a redirect to another page, is not "no alerts".
        for kwargs in ({"page": "alerts-index-variant-a.html"}, {"url": "https://www.doc.govt.nz/parks-and-recreation/places-to-go/"}):
            with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stdout(io.StringIO()):
                run([], **kwargs)
            self.assertEqual(ctx.exception.code, 6)

    def test_track_page_without_alerts_component_is_unknown(self):
        page = "<title>Some Track</title><main><h1>Some Track</h1></main>"
        with patch.object(cli, "request_text", return_value=(page, "https://www.doc.govt.nz/x")):
            summary = cli.summarize_doc_page("https://www.doc.govt.nz/x")
        self.assertEqual((summary["alerts_status"], summary["alerts_count"]), ("unknown", None))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.print_track({"page": summary, "match": {}, "query": "x"})
        self.assertIn("UNKNOWN", out.getvalue())

    def test_region_names(self):
        with patch.object(cli, "request_text", return_value=(read_fixture("alerts-index-variant-a.html"), cli.ALERTS_INDEX)), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.resolve_region("Coromandel alerts")["slug"], "coromandel")
            for bad in ("land", "atlantis", " "):  # ambiguous, unknown, empty
                with self.assertRaises(SystemExit) as ctx:
                    cli.resolve_region(bad)
                self.assertEqual(ctx.exception.code, 2)


NOW_MS = int(dt.datetime.now(dt.timezone.utc).timestamp() * 1000)
LAYERS = json.loads(read_fixture("doc-layers.json"))


def fake_layers(edited: int = NOW_MS, rows: dict | None = None, page_size: int = 2000):
    """Serve the fixture layers the way ArcGIS does, one page at a time."""
    rows = LAYERS if rows is None else {**LAYERS, **rows}

    def fetch(url, **_kwargs):
        service = url.split("/services/")[1].split("/")[0]
        params = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        if "where" not in params:
            return {"editingInfo": {"dataLastEditDate": edited}}
        found = rows[service]
        if "geometry" in params:
            lon, lat = map(float, params["geometry"].split(","))
            found = [f for f in found if cli.doc_layers.distance_km((lat, lon), f["geometry"]) * 1000 <= float(params.get("distance", 0))]
        if params["where"].startswith("OBJECTID IN"):
            wanted = set(map(int, params["where"][13:-1].split(",")))
            found = [f for f in found if f["attributes"]["OBJECTID"] in wanted]
        if params.get("returnCountOnly") == "true":
            return {"count": len(found)}
        if params.get("returnIdsOnly") == "true":
            return {"objectIds": [f["attributes"]["OBJECTID"] for f in found]}
        start = int(params["resultOffset"])
        if params["returnGeometry"] == "false":
            found = [{"attributes": f["attributes"]} for f in found]
        return {"features": found[start : start + page_size]}

    return patch.object(cli.json_reply, "fetch_json", side_effect=fetch)


class DocLayerTests(unittest.TestCase):
    def fail_code(self, argv: list[str]) -> int:
        out = io.StringIO()
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            cli.main([*argv, "--json"])
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["results"], [])
        self.assertEqual(payload["error"]["code"], ctx.exception.code)
        return ctx.exception.code

    def test_places(self):
        with fake_layers(page_size=1):  # also proves every page is read
            hut = run_cli_json(["places", "--type", "hut", "--query", "pinnacles main", "--json"])["results"][0]
            self.assertEqual((hut["name"], hut["bunks"], hut["status"]), ("Pinnacles Main Hut", 80, "open"))
            near = run_cli_json(["places", "--near", "-37.04,175.71", "--radius-km", "5", "--type", "hut", "--json"])
            self.assertEqual([r["name"] for r in near["results"]], ["Pinnacles Main Hut"])
            self.assertAlmostEqual(near["results"][0]["distance_km"], 0.33, 1)
            camp = run_cli_json(["places", "--type", "campsite", "--json"])["results"][0]
            self.assertEqual((camp["dogs"], camp["unpowered_sites"]), ("No Dogs", 12))
            dogs = run_cli_json(["places", "--dogs", "--json"])["results"]
            self.assertEqual({r["dogs"] for r in dogs}, {"Dogs allowed - under control"})
            self.assertEqual(self.fail_code(["places", "--type", "hut", "--dogs"]), 7)
            for bad in ("175.7,-37.0", "x", "nan,175", "51.5,0.1"):
                self.assertEqual(self.fail_code(["places", "--near", bad]), 2)
            self.assertEqual(self.fail_code(["places", "--radius-km", "5"]), 2)
            self.assertEqual(self.fail_code(["places", "--near", "-37.0,175.7", "--radius-km", "500"]), 2)

    def test_pages_that_overlap_are_refused(self):
        """Regression: a row sent twice made up the count for one that was left out, which then read as "no match"."""
        track = LAYERS["DOC_Tracks_Open_Data"][0]
        with fake_layers(rows={"DOC_Tracks_Open_Data": [track, track]}, page_size=1):
            self.assertEqual(self.fail_code(["places", "--type", "track", "--query", "poulter"]), 5)
        # One row retired and one added between pages: no repeat and the right count, but the second row is skipped.
        rows = []
        for number in (1, 2, 3, 4):
            rows.append(json.loads(json.dumps(track)))
            rows[-1]["attributes"]["OBJECTID"] = number
        served = rows[:3]
        with fake_layers(rows={"DOC_Tracks_Open_Data": served}, page_size=1) as fetch:
            serve = fetch.side_effect

            def refresh(url, **kwargs):
                reply = serve(url, **kwargs)
                if "resultOffset=0" in url:
                    served[:] = rows[1:]
                return reply
            fetch.side_effect = refresh
            self.assertEqual(self.fail_code(["places", "--type", "track", "--query", "poulter"]), 5)

    def test_a_refresh_between_two_reads_is_refused(self):
        """Regression: rows are joined to their place by OBJECTID, so after a refresh a track was shown at another track's place."""
        for argv, second_read in (
            (["places", "--type", "track"], "OBJECTID+IN"),
            (["pesticides", "--status", "laid"], "OBJECTID+IN"),
            (["pesticides", "--status", "laid", "--near=-37.97,176.6"], "geometry="),
            (["hunting", "--query", "kaimanawa"], "OBJECTID+IN"),
        ):
            with fake_layers() as fetch:
                self.assertTrue(run_cli_json([*argv, "--json"])["results"], argv)
                serve, refreshed = fetch.side_effect, []

                def refresh(url, **kwargs):
                    if second_read in url:
                        refreshed.append(url)
                    reply = serve(url, **kwargs)
                    return {"editingInfo": {"dataLastEditDate": NOW_MS + 1000}} if refreshed and "editingInfo" in reply else reply
                fetch.side_effect = refresh
                self.assertEqual(self.fail_code(argv), 5, argv)
                self.assertTrue(refreshed)
        # Rows removed between pages: "try again", not "the source has changed its layout".
        with fake_layers(page_size=0) as fetch:
            serve, asked = fetch.side_effect, []

            def shrink(url, **kwargs):
                asked.append(url)
                reply = serve(url, **kwargs)
                return {"editingInfo": {"dataLastEditDate": NOW_MS + len(asked) * 1000}} if "editingInfo" in reply else reply
            fetch.side_effect = shrink
            self.assertEqual(self.fail_code(["places", "--type", "track"]), 5)

    def test_no_request_can_be_answered_from_a_saved_copy(self):
        """Regression: ArcGIS answered the second edit-time check with its copy of the first, which hid a refresh."""
        with fake_layers() as fetch:
            run_cli_json(["places", "--type", "track", "--json"])
            urls = [call.args[0] for call in fetch.call_args_list]
            self.assertGreater(len(urls), 4)
            self.assertEqual(len(urls), len(set(urls)))

    def test_unclear_status_is_not_open(self):
        track = json.loads(json.dumps(LAYERS["DOC_Tracks_Open_Data"][0]))
        for raw in ("INIT", "REMD TSI", None):
            track["attributes"]["CharValue2"] = raw
            self.assertEqual(cli.doc_layers.normalize_place("track", track, None)["status"], "unknown")
        track["attributes"]["CharValue2"] = "CLSD"
        self.assertEqual(cli.doc_layers.normalize_place("track", track, None)["status"], "closed")

    def test_1080_is_found_and_empty_is_not_an_all_clear(self):
        with fake_layers():
            found = run_cli_json(["pesticides", "--near=-37.97,176.6", "--pesticide", "1080", "--json"])
            self.assertEqual(found["results"][0]["pesticide"], "Sodium fluoroacetate")
            self.assertEqual(found["results"][0]["common_name"], "1080")
            empty = run_cli_json(["pesticides", "--near=-41.29,174.78", "--radius-km", "1", "--json"])
            self.assertEqual(empty["results"], [])
            self.assertEqual(empty["meta"]["finding"], "none_listed")
            self.assertIn("NOT mean the area is free of poison", empty["meta"]["finding_meaning"])
            self.assertEqual(empty["meta"]["statuses_checked"], ["laid", "planned", "proposed"])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.main(["pesticides", "--near=-41.29,174.78", "--radius-km", "1"])
            self.assertTrue(out.getvalue().startswith("NONE LISTED - NOT AN ALL-CLEAR"))
            self.assertEqual(self.fail_code(["pesticides", "--pesticide", "bananas"]), 2)
            # Known poison, none in this status: an empty answer, not "unknown poison".
            self.assertEqual(run_cli_json(["pesticides", "--pesticide", "brodifacoum", "--status", "planned", "--json"])["results"], [])

    def test_block_without_a_named_poison_survives_the_filter(self):
        block = json.loads(json.dumps(LAYERS["Pesticides_HaveBeenLaid_HFV"][0]))
        block["attributes"].update(Pesticide=None, PesticideTradeName=None)
        record = cli.doc_layers.normalize_block("laid", block, None, set())
        self.assertEqual(record["pesticide"], "not stated")
        self.assertTrue(cli.doc_layers._is_pesticide(record, "sodium fluoroacetate"))

    def test_lead_agency_is_shown_as_published(self):
        for name in ("TB Free", "Jo Example", "Jo Example c/- Example Quarries Ltd"):
            self.assertEqual(cli.doc_layers.lead_agency(f" {name} "), name)
        self.assertIsNone(cli.doc_layers.lead_agency(" "))

    def test_a_point_just_outside_an_area_is_not_inside(self):
        """Regression: the distance was rounded to 0.0 km and that was read as inside."""
        with fake_layers():
            [block] = [r for r in run_cli_json(["pesticides", "--status", "laid", "--near=-39.149129,176.83708", "--json"])["results"] if r["distance_km"] < 0.1]
            self.assertEqual((block["point_is_inside_block"], block["distance_km"]), (False, 0.01))

    def test_hunting(self):
        with fake_layers():
            data = run_cli_json(["hunting", "--query", "kaimanawa", "--json"])
            self.assertEqual(data["results"][0]["hunting_status"], "Permitted")
            self.assertIn("permit first", " ".join(data["meta"]["warnings"]))
            self.assertEqual(self.fail_code(["hunting"]), 2)

    def test_layers_fail_closed(self):
        renamed = json.loads(json.dumps(LAYERS["DOC_Huts_Open_Data"]).replace("USER_STATUS", "STATE"))
        dropped = json.loads(json.dumps(LAYERS["Pesticides_WillBeLaid_HFV"]).replace('"Pesticide"', '"Poison"'))
        for rows, argv in (
            ({"DOC_Huts_Open_Data": renamed}, ["places", "--type", "hut"]),
            ({"Pesticides_WillBeLaid_HFV": dropped}, ["pesticides"]),
            ({"Pesticides_HaveBeenLaid_HFV": []}, ["pesticides"]),  # a whole layer empty
        ):
            with fake_layers(rows=rows):
                self.assertEqual(self.fail_code(argv), 6)
        with fake_layers(page_size=0):  # count says rows exist, pages are empty
            self.assertEqual(self.fail_code(["pesticides"]), 6)
        for error, code in ((nzfetch.Blocked("403"), 4), (nzfetch.FetchError("HTTP 503"), 5)):
            with patch.object(cli.json_reply, "fetch_json", side_effect=error):
                self.assertEqual(self.fail_code(["pesticides"]), code)
        with patch.object(cli.json_reply, "fetch_json", return_value={"error": {"code": 400, "message": "bad"}}):
            self.assertEqual(self.fail_code(["pesticides"]), 5)
        with fake_layers(edited=NOW_MS - 30 * 86400000):
            data = run_cli_json(["pesticides", "--json"])
            self.assertTrue(data["meta"]["warnings"][0].startswith("STALE"))


def main() -> int:
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(case) for case in (DocNzRegressionTests, DocLayerTests))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
