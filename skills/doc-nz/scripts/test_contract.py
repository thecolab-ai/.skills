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

        with patch.object(nzfetch, "fetch_json", return_value={"GWPlaceData": [{"Latitude": float("nan")}]}):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 6)

        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            cli.normalize_great_walk({"PlaceId": 1, "Name": "Bad", "Latitude": float("nan")})
        self.assertEqual(ctx.exception.code, 6)

    def test_blocked_and_outage_exit_codes(self):
        with patch.object(nzfetch, "fetch_json", side_effect=nzfetch.Blocked("blocked")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 4)

        with patch.object(nzfetch, "fetch_json", side_effect=nzfetch.RateLimited("429")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_doc_json("alerts/guid/123")
            self.assertEqual(ctx.exception.code, 4)

        with patch.object(nzfetch, "fetch_json", side_effect=nzfetch.FetchError("HTTP 503 from upstream")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 5)

        with patch.object(nzfetch, "fetch_json", side_effect=nzfetch.FetchError("invalid JSON from upstream: Expecting value")):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
                cli.request_booking_json("search/getgreatwalkplaces/false/isCashier")
            self.assertEqual(ctx.exception.code, 6)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DocNzRegressionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    audit = run_contract_test(SKILL_DIR)
    return 0 if audit == 0 and result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
