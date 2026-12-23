#!/usr/bin/env python3
"""Offline adapter tests: stale, missing, impossible and conflicting data.

Canterbury and Wellington fixtures are trimmed real pages (CC BY 4.0). Horizons,
Hawke's Bay and Gisborne terms are tighter, so their fixtures copy the page
layout with made-up sites and numbers.
"""
import contextlib
import copy
import io
import json
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import cli
import sources as s

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
NOW = datetime(2026, 12, 22, 14, 30, tzinfo=s.NZ)
ASHBURTON = {"id": "68801", "name": "Ashburton River @ SH1 Bridge (Recorder)", "kind": "flow", "method": "Hydrotel"}


def feed():
    return json.loads((FIXTURES / "canterbury-68801.json").read_text(encoding="utf-8"))


def canterbury(payload=None, band="Band 4", now=NOW, site=ASHBURTON):
    return s.parse_canterbury(payload or feed(), site, band, now)


def change(payload, day, band, **values):
    for row in payload["data"]["item"]:
        if row["RestrictionDate"].startswith(day) and (band is None or row["BandDescription"] == band):
            row.update(values)
    return payload


def flows(value=2.0, *, end=NOW, hours=40, step=10):
    count = hours * 60 // step
    return [(end - timedelta(minutes=step * (count - i)), value) for i in range(count + 1)]


class Canterbury(unittest.TestCase):
    def test_uses_todays_row_and_not_tomorrows(self):
        [row] = canterbury()
        self.assertEqual((row["status"], row["council_published"]["allocation_percent"]), (s.PARTLY, 20.0))
        self.assertEqual(row["reading"]["time"], "2026-12-22T00:00:00+13:00")
        self.assertEqual(row["next_day"]["allocation_percent"], 0.0)
        self.assertTrue(any("tomorrow" in w for w in row["warnings"]))
        [later] = canterbury(now=NOW + timedelta(days=1))
        self.assertEqual(later["status"], s.RESTRICTED)

    def test_an_empty_figure_for_tomorrow_is_unknown_and_today_still_answers(self):
        """Regression: an allocation not filled in yet was printed as "None%" and crashed the text answer."""
        for blank in (None, "", "101"):
            payload = change(feed(), "2026-12-23", "Band 4", BandAllocation=blank)
            [row] = canterbury(payload)
            self.assertEqual((row["status"], row["next_day"]), (s.PARTLY, None))
            self.assertIn("tomorrow is unknown", " ".join(row["warnings"]))
            self.assertNotIn("None%", json.dumps(row))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.print_status(row)
            self.assertIn("tomorrow is unknown", out.getvalue())

    def test_all_bands_listed_and_numbers_not_confused_with_names(self):
        rows = canterbury(band=None)
        self.assertEqual([r["band"] for r in rows], ["Band 1", "Band 1 (Awug Voluntary Roster)", "Band 4", "Band 5", "Band 9", "Band 13"])
        [five] = canterbury(band="5")
        self.assertEqual((five["band_number"], five["status"]), ("6", s.RESTRICTED))
        self.assertIn("internal band number is 6", five["warnings"][0])
        self.assertEqual(len(canterbury(band="1")), 2)
        with self.assertRaises(s.BadRequest):
            canterbury(band="6")

    def test_band_with_no_row_today_is_listed_as_unknown(self):
        def without(band, *days):
            payload = feed()
            payload["data"]["item"] = [r for r in payload["data"]["item"] if r["BandDescription"] != band or not r["RestrictionDate"].startswith(days)]
            return payload

        for band in ("Band 1", "Band 5", "Band 9"):
            for days in (("2026-12-22",), ("2026-12-21", "2026-12-22"), ("2026-12-22", "2026-12-23")):
                with self.subTest(band=band, days=days):
                    rows = {r["band"]: r for r in canterbury(without(band, *days), band=None)}
                    self.assertEqual(list(rows), [r["band"] for r in canterbury(band=None)])
                    self.assertEqual((rows[band]["status"], rows[band]["status_decided_by"]), (s.UNKNOWN, None))
                    self.assertTrue(rows[band]["unknown_reasons"])
                    self.assertEqual(rows["Band 4"]["status"], s.PARTLY)
                    self.assertEqual(rows[band]["status"], canterbury(without(band, *days), band=band)[0]["status"])
        # A band the council last mentioned months ago is dated, so it can be told apart from a gap today.
        old = canterbury(band=None)[-1]
        self.assertEqual((old["band"], old["status"]), ("Band 13", s.UNKNOWN))
        self.assertIn("2026-08-12", old["unknown_reasons"][0])

    def test_stale(self):
        for row in canterbury(now=NOW + timedelta(days=2), band=None):
            self.assertEqual((row["status"], row["status_decided_by"]), (s.UNKNOWN, None))
        [old_band] = canterbury(band="Band 13")
        self.assertEqual(old_band["status"], s.UNKNOWN)
        self.assertIn("not today", old_band["unknown_reasons"][0])

    def test_missing(self):
        for empty in ({"data": None}, {"data": {"item": []}}):
            [row] = canterbury(empty)
            self.assertEqual(row["status"], s.UNKNOWN)
        for field in ("BandAllocation", "AssessedFlow"):
            for value in (None, ""):
                [row] = canterbury(change(feed(), "2026-12-22", None, **{field: value}))
                self.assertEqual(row["status"], s.UNKNOWN, field)

    def test_single_row_is_not_a_list(self):
        payload = feed()
        payload["data"]["item"] = next(r for r in payload["data"]["item"] if r["RestrictionDate"].startswith("2026-12-22") and r["BandDescription"] == "Band 4")
        self.assertEqual(canterbury(payload)[0]["status"], s.PARTLY)

    def test_impossible(self):
        for values in ({"BandAllocation": "120"}, {"BandAllocation": "-5"}, {"AssessedFlow": "-1.5"}, {"AssessedFlow": "9999999"}, {"BandAllocation": "NaN"}):
            [row] = canterbury(change(feed(), "2026-12-22", None, **values))
            self.assertEqual(row["status"], s.UNKNOWN, values)
        well = dict(ASHBURTON, kind="groundwater_level")
        [row] = canterbury(change(feed(), "2026-12-22", None, AssessedFlow="-12.4"), site=well)
        self.assertEqual((row["status"], row["reading"]["kind"]), (s.PARTLY, "groundwater_level"))

    def test_conflicting(self):
        payload = feed()
        twin = copy.deepcopy(next(r for r in payload["data"]["item"] if r["RestrictionDate"].startswith("2026-12-22") and r["BandDescription"] == "Band 4"))
        twin["BandAllocation"] = "100"
        payload["data"]["item"].append(twin)
        self.assertIn("conflicting", canterbury(payload)[0]["unknown_reasons"][0])
        [row] = canterbury(change(feed(), "2026-12-22", "Band 1", AssessedFlow="3.1"))
        self.assertIn("different assessed values", row["unknown_reasons"][0])

    def test_carried_forward_value_is_flagged(self):
        base = next(r for r in feed()["data"]["item"] if r["BandDescription"] == "Band 4")
        rows = [dict(base, RestrictionDate=f"2026-12-{d:02d}T00:00:00+13:00", AssessedFlow="0.333", BandAllocation="100") for d in range(10, 23)]
        [row] = canterbury({"data": {"item": rows}})
        self.assertIn("has not changed since 2026-12-10", row["warnings"][0])
        self.assertEqual(row["reading"]["unchanged_since"], "2026-12-10")

    def test_changed_format(self):
        payload = feed()
        del payload["data"]["item"][0]["BandAllocation"]
        for bad in (payload, {"error": 1}, [], change(feed(), "2026-12-22", None, SiteNo="1")):
            with self.assertRaises(s.SourceChanged):
                s.parse_canterbury(bad, ASHBURTON, None, NOW)
        with self.assertRaises(s.SourceChanged):
            s.parse_canterbury_sites({"features": [], "exceededTransferLimit": True})


def hb(rows):
    body = "".join(
        f"<tr><td class='gohighcharts'><a href='#1'>{name}</a><br /><strong>Last Sample:</strong> {day}</td><td>{flow}</td><td>"
        + "".join(f"<img src='../images/lf_{'green' if w == 'OK' else 'red'}.png' />{w} - {t} l/s<br />" for w, t in triggers)
        + "<a href='https://example.invalid/bans'>View Historic Bans</a></td></tr>"
        for name, day, flow, triggers in rows
    )
    return f"<table><tr><th>Site Name</th><th>Measured Flow</th><th>Status</th></tr>{body}</table>"


class HawkesBay(unittest.TestCase):
    def one(self, day="22-12-2026", flow="150.00 l/s", triggers=(("OK", "100.00"), ("Ban", "200.00")), band=None, page=None):
        sites = s.parse_hawkes_bay(page or hb([("Fern Stream at Test Road", day, flow, triggers)]))
        return s.hawkes_bay_records(sites, sites[0], band, NOW)

    def test_every_trigger_with_the_councils_word(self):
        rows = self.one()
        self.assertEqual([(r["trigger"]["value"], r["status"], r["council_published"]["label"]) for r in rows], [(100, s.NOT_RESTRICTED, "OK"), (200, s.RESTRICTED, "Ban")])
        self.assertEqual(rows[0]["reading"]["time"], "2026-12-22T00:00:00+13:00")
        self.assertEqual(len(self.one(band="200 l/s")), 1)
        with self.assertRaises(s.BadRequest):
            self.one(band="150")

    def test_stale_and_future(self):
        self.assertEqual(self.one(day="21-12-2026")[0]["status"], s.NOT_RESTRICTED)
        for day in ("20-12-2026", "13-10-2026", "23-12-2026"):
            for row in self.one(day=day):
                self.assertEqual(row["status"], s.UNKNOWN, day)
                self.assertIsNotNone(row["council_published"])

    def test_missing_impossible_and_conflicting(self):
        self.assertEqual(self.one(triggers=())[0]["status"], s.UNKNOWN)
        for flow in ("", "- l/s", "-5.00 l/s", "99999999 l/s"):
            self.assertEqual(self.one(flow=flow)[0]["status"], s.UNKNOWN, flow)
        self.assertEqual(self.one(triggers=(("OK", "200.00"),))[0]["status"], s.UNKNOWN)
        self.assertEqual(self.one(triggers=(("Ban", "100.00"),))[0]["status"], s.UNKNOWN)
        self.assertEqual({r["status"] for r in self.one(triggers=(("OK", "150"), ("Ban", "150")))}, {s.UNKNOWN})
        swapped = hb([("Fern Stream", "22-12-2026", "150.00 l/s", (("OK", "100"),))]).replace("lf_green", "lf_red")
        self.assertEqual(self.one(page=swapped)[0]["status"], s.UNKNOWN)
        reworded = hb([("Fern Stream", "22-12-2026", "150.00 l/s", (("OK", "100"),))]).replace("<br /><a", "<br />Suspended<a")
        self.assertEqual(self.one(page=reworded)[0]["status"], s.UNKNOWN)

    def test_suspicious_values_are_flagged(self):
        self.assertIn("within 1 l/s", self.one(flow="101.00 l/s")[0]["warnings"][0])
        page = hb([("A Stream", "22-12-2026", "2025.00 l/s", (("OK", "100"),)), ("B Stream", "22-12-2026", "2025.00 l/s", ())])
        self.assertIn("placeholder", self.one(page=page)[0]["warnings"][0])

    def test_changed_format(self):
        for page in ("<html></html>", hb([]), hb([("A", "22-12-2026", "1 l/s", ())]).replace("Measured Flow", "Flow"), hb([("A", "31-02-2026", "1 l/s", ())])):
            with self.assertRaises(s.SourceChanged):
                s.parse_hawkes_bay(page)


def horizons(rows, counts=None, labels=("", "--warn", "--alert")):
    names = list(s.HZ_LABELS)
    if counts is None:
        shade = [r[2] for r in rows]
        counts = [shade.count("") + shade.count("--info"), shade.count("--warn"), shade.count("--alert")]
    legend = "".join(f'<tr class="{c}"><td class="{c}">{n}</td><td>{k}</td><td>0</td></tr>' for c, n, k in zip(labels, names, counts))
    body = "".join(f'<tr class="{c}"><td class="{"" if c == "--info" else c}">{n}</td><td>{f}</td><td>1</td></tr>' for n, f, c in rows)
    return (f"<table><tr><th>Legend (Shading)</th><th>Number of sites</th><th>Number of consents</th></tr>{legend}</table>"
            f"<table><tr><th>Flow site</th><th>Latest flow (l/s)</th><th>Consent holders potentially in restriction</th></tr>{body}</table>")


class Horizons(unittest.TestCase):
    ROWS = [("Fern at Bridge", "1500", ""), ("Fern at Weir", "1059125", ""), ("Moss at Ford", "39", "--warn"), ("Reed at Farm", "0", "--alert"), ("Kelp at Mouth", "No site / data", "--info")]

    def one(self, index=0, readings=None, error=None, page=None):
        sites = s.parse_horizons(page or horizons(self.ROWS))
        return s.horizons_record(sites, sites[index], readings, error, NOW)

    def test_council_shading(self):
        self.assertEqual(self.one(0, flows(1500))["status"], s.NOT_RESTRICTED)
        self.assertEqual(self.one(2, flows(39))["status"], s.NEARING)
        self.assertEqual(self.one(3, flows(0))["status"], s.RESTRICTED)

    def test_undated_page_needs_the_flow_server(self):
        self.assertEqual(self.one(0, None, "it refused this network")["status"], s.UNKNOWN)
        self.assertEqual(self.one(0, [])["status"], s.UNKNOWN)
        self.assertEqual(self.one(0, flows(1500, end=NOW - timedelta(hours=7)))["status"], s.UNKNOWN)
        self.assertEqual(self.one(0, flows(1500, end=NOW + timedelta(hours=1)))["status"], s.UNKNOWN)

    def test_newest_flow_that_cannot_be_read_leaves_the_status_unknown(self):
        """Regression: unreadable values were dropped, so an older flow vouched for the undated page."""
        def reply(*entries):
            rows = "".join(f"<E><T>2026-12-22T{t}:00</T>{f'<I1>{v}</I1>' if v else ''}</E>" for t, v in entries)
            return s.parse_hilltop('<Hilltop><Measurement SiteName="Fern at Bridge"><DataSource><ItemInfo><Units>l/s</Units></ItemInfo></DataSource>'
                                   f"<Data>{rows}</Data></Measurement></Hilltop>", "Fern at Bridge")
        clock = NOW.astimezone(s.NZST)
        before, newest = ((clock - timedelta(minutes=m)).strftime("%H:%M") for m in (30, 15))
        for unread in ("NaN", ""):
            row = self.one(0, reply((before, "1500"), (newest, unread)))
            self.assertEqual((row["status"], row["reading"]["value"]), (s.UNKNOWN, 1500))
            self.assertIn("could not be read", row["unknown_reasons"][0])
        self.assertEqual(self.one(0, reply((before, "NaN"), (newest, "1500")))["status"], s.NOT_RESTRICTED)
        self.assertEqual(self.one(0, reply((before, "NaN"), (newest, "NaN")))["status"], s.UNKNOWN)
        self.assertEqual(s.previous_day([(NOW - timedelta(hours=h), None) for h in range(48)], NOW)["readings"], 0)

    def test_a_page_that_matches_only_an_older_flow_is_not_current(self):
        falling = flows(1500, end=NOW - timedelta(hours=8), hours=12) + flows(500, end=NOW, hours=7)
        row = self.one(0, falling)
        self.assertEqual((row["status"], row["reading"]["value"], row["council_published"]["label"]), (s.UNKNOWN, 500, "Sites not in restriction"))
        self.assertIn("may be out of date", row["unknown_reasons"][0])

    def test_a_flow_between_two_recent_readings_is_not_a_match(self):
        jumped = flows(1500, end=NOW - timedelta(hours=3), hours=12) + [(NOW - timedelta(minutes=30), 900), (NOW, 2100)]
        row = self.one(0, jumped)
        self.assertEqual((row["status"], row["council_published"]["label"], row["reading"]["value"]), (s.UNKNOWN, "Sites not in restriction", 2100))
        self.assertIn("matches no reading", row["unknown_reasons"][0])
        self.assertEqual(self.one(0, jumped[:-2] + [(NOW - timedelta(minutes=30), 1500), (NOW, 2100)])["status"], s.NOT_RESTRICTED)

    def test_impossible_missing_and_conflicting(self):
        self.assertIn("not a believable flow", self.one(1, flows(1059125))["unknown_reasons"][0])
        self.assertEqual(self.one(4, flows(5))["status"], s.UNKNOWN)
        self.assertIn("ranged from", self.one(0, flows(4000))["unknown_reasons"][0])
        self.assertEqual(self.one(0, flows(1500), page=horizons(self.ROWS, counts=[9, 1, 1]))["status"], s.UNKNOWN)
        mixed = horizons(self.ROWS).replace('<tr class=""><td class="">Fern at Bridge', '<tr class=""><td class="--alert">Fern at Bridge')
        self.assertEqual(self.one(0, flows(1500), page=mixed)["status"], s.UNKNOWN)

    def test_changed_format(self):
        for page in ("", horizons([]), horizons([("A at B", "low", "")]), horizons([("A at B", "5", "--new")], counts=[0, 0, 0]),
                     horizons(self.ROWS).replace("Sites in restriction", "Sites closed"), horizons(self.ROWS, labels=("", "", ""))):
            with self.assertRaises(s.SourceChanged):
                s.parse_horizons(page)

    def test_colours_follow_the_legend(self):
        rows = [(n, f, {"--alert": "--red"}.get(c, c)) for n, f, c in self.ROWS]
        page = horizons(rows, counts=[3, 1, 1], labels=("", "--warn", "--red"))
        self.assertEqual(self.one(3, flows(0), page=page)["status"], s.RESTRICTED)


class Wellington(unittest.TestCase):
    PAGE = (FIXTURES / "wellington-page.html").read_text(encoding="utf-8")

    def one(self, name, readings=None, band=None, now=NOW, page=None, error="offline"):
        rows = s.parse_wellington(page or self.PAGE)
        site, _ = s.resolve_site(name, s.wellington_sites(rows))
        return s.wellington_records(rows, site, band, readings, error, now)

    def test_cutoffs_beside_flow_without_a_status(self):
        [row] = self.one("Taueru River at Te Whiti Rd Bridge", flows(100))
        self.assertEqual((row["status"], row["status_decided_by"]), (s.NOT_DECLARED, None))
        self.assertEqual([c["applies_when_flow_is_below_l_s"] for c in row["trigger"]], [250, 185])
        self.assertEqual(row["reading"]["time"], "2026-12-22T14:30+13:00")
        self.assertTrue(row["previous_day_flow"]["complete"])

    def test_takes_at_one_site_are_kept_apart(self):
        rows = self.one("Ruamahanga River at Wardells", flows(3000))
        self.assertEqual([[(c["applies_when_flow_is_below_l_s"], c["applies_to"]) for c in r["trigger"]] for r in rows],
                         [[(5000, "some consents"), (2700, "most consents"), (2400, "most consents")], [(2400, "most consents")]])
        self.assertEqual(len(self.one("Ruamahanga River at Wardells", flows(3000), band="groundwater")), 1)

    def test_unknown_when_missing_stale_or_wrong_season(self):
        name = "Otakura Stream at Weir"
        self.assertEqual(self.one(name, flows(60))[0]["status"], s.NOT_DECLARED)
        for readings in (None, [], flows(60, end=NOW - timedelta(hours=8)), flows(-3), flows(float(10**9))):
            self.assertEqual(self.one(name, readings)[0]["status"], s.UNKNOWN)
        [old] = self.one(name, flows(60, end=NOW + timedelta(days=365)), now=NOW + timedelta(days=365))
        self.assertIn("2026-2027 season, not 2027-2028", old["unknown_reasons"][0])

    def test_no_guess_where_the_council_gives_no_cutoff(self):
        for name in ("Makoura Stream at Colombo Rd", "Makahakaha @ Gladstone Rd eastern culvert Monitoring site is in the process of being recommissioned", "Gollans Stream (no real time site)"):
            for row in self.one(name, flows(60)):
                self.assertEqual(row["status"], s.UNKNOWN, name)

    def test_cutoff_text_conflicts(self):
        good = "No restrictions above 95 l/sec (0.095m3/sec) Full restrictions (cease take) when flow less than 95 l/sec (0.095m3/sec)"
        self.assertEqual(s.parse_wellington_cutoffs(good)[1], [])
        for bad in (good.replace("0.095", "0.95"), good.replace("above 95 l/sec (0.095", "above 80 l/sec (0.080"), good + " or 40 l/sec overnight", "Ban below 5 l/sec (0.005m3/sec)", "Check each consent"):
            cutoffs, reasons = s.parse_wellington_cutoffs(bad)
            self.assertEqual((cutoffs, bool(reasons)), ([], True), bad)

    def test_changed_format(self):
        self.assertEqual(self.PAGE.count("site=Otakura"), 1)
        extra = re.sub(r"(site=Otakura.*?)</tr>", r"\1<td>new</td></tr>", self.PAGE, flags=re.S)
        short = re.sub(r"(site=Otakura.*?</td>).*?</tr>", r"\1</tr>", self.PAGE, flags=re.S)
        unlinked = self.PAGE.replace("site=Otakura", "place=Otakura").replace("</a>", "</a><a href='?site=Other'>x</a>")
        for page in ("<p>none</p>", self.PAGE.replace("Restrictions that apply to most", "Notes for"), extra, short, unlinked):
            with self.assertRaises(s.SourceChanged):
                s.parse_wellington(page)


GISBORNE = "".join(
    f"<h3>{river}</h3><ul><li><strong>A Block allocation cap</strong> of 9 l/s and a minimum flow of {a} l/s.</li><li><strong>B Block allocation cap</strong> of 9 l/s (instantaneous take) starting at {b} l/s.</li></ul>"
    f"<p>If you have a&nbsp;<strong>B Block</strong> allocation, you must stop using water when the river flow reaches {b} litres per second.</p><p>For an <strong>A Block</strong> Test allocation you must stop at {a} litres per second.</p>"
    for river, a, b in (("Waipaoa River", 11, 44), ("Te Arai River", 6, 22))
) + "<h3>Checking low river flows</h3>"


class Gisborne(unittest.TestCase):
    def one(self, readings, cutoffs="page", band=None):
        cutoffs = s.parse_gisborne(GISBORNE)["Te Arai River at Pykes Weir"] if cutoffs == "page" else None
        return s.gisborne_records(s.GDC_SITES[1], cutoffs, "it refused this network", band, readings, "offline", NOW)

    def test_cutoffs_beside_flow_without_a_status(self):
        rows = self.one(flows(3))
        self.assertEqual([(r["band"], r["status"], r["trigger"][0]["applies_when_flow_is_at_or_below_l_s"]) for r in rows], [("A block", s.NOT_DECLARED, 6), ("B block", s.NOT_DECLARED, 22)])
        self.assertEqual(rows[0]["previous_day_flow"]["median_l_s"], 3)
        self.assertEqual(len(self.one(flows(3), band="b block")), 1)

    def test_unknown_when_incomplete_blocked_or_stale(self):
        gap = [r for r in flows(3) if not 10 <= r[0].astimezone(s.NZST).hour <= 14 or r[0].astimezone(s.NZST).day == 22]
        self.assertIn("incomplete", self.one(gap)[0]["unknown_reasons"][0])
        for readings in (None, [], flows(3, hours=2), flows(3, end=NOW - timedelta(hours=9))):
            self.assertEqual(self.one(readings)[0]["status"], s.UNKNOWN)
        [row, _] = self.one(flows(3), cutoffs=None)
        self.assertEqual((row["status"], row["trigger"]), (s.UNKNOWN, None))

    def test_unreadable_values_make_the_previous_day_incomplete(self):
        """Regression: values that could not be read were left out of yesterday's average, which was still called complete."""
        readings = flows(1000, step=15)
        hidden = {t for t, _ in readings[60:65]}
        [row, _] = self.one([(t, None if t in hidden else v) for t, v in readings])
        day = row["previous_day_flow"]
        self.assertEqual((day["unreadable_readings"], day["complete"], day["mean_l_s"]), (5, False, 1000))
        self.assertIn("incomplete", row["unknown_reasons"][0])
        self.assertTrue(self.one(readings)[0]["previous_day_flow"]["complete"])
        # Regression: today's reading at midnight was counted in yesterday's figures.
        midnight = NOW.astimezone(s.NZST).replace(hour=0, minute=0, second=0, microsecond=0)
        yesterday = [(midnight - timedelta(hours=n), 100) for n in range(24, 0, -1)]
        for value in (2500, None):
            day = s.previous_day([*yesterday, (midnight, value)], NOW)
            self.assertEqual((day["mean_l_s"], day["readings"], day["unreadable_readings"], day["complete"]), (100, 24, 0, True))
        self.assertFalse(s.previous_day([*yesterday[:-3], (midnight, 100)], NOW)["complete"])
        self.assertIn("none could be read", s.judge_flow([(NOW, None)], NOW)[1][0])

    def test_conflicting_or_changed_page(self):
        for page in ("", GISBORNE.replace("stop at 6 litres", "stop at 7 litres"), GISBORNE.replace("must stop", "should stop")):
            with self.assertRaises(s.SourceChanged):
                s.parse_gisborne(page)


class Hilltop(unittest.TestCase):
    XML = ('<?xml version="1.0" ?><Hilltop><Measurement SiteName="Fern at Weir"><DataSource><ItemInfo><Units>{unit}</Units></ItemInfo></DataSource>'
           "<Data><E><T>2026-12-22T13:20:00</T><I1>0.0611866</I1></E></Data></Measurement></Hilltop>")

    def test_units_and_standard_time(self):
        for unit in ("m&#179;/sec", "cumecs"):
            [(when, value)] = s.parse_hilltop(self.XML.format(unit=unit), "Fern at Weir")
            self.assertAlmostEqual(value, 61.1866)
            self.assertEqual(when.astimezone(s.NZ).isoformat(), "2026-12-22T14:20:00+13:00")

    def test_no_data_and_changed_format(self):
        self.assertEqual(s.parse_hilltop("<HilltopServer><Error>No data for Flow at X</Error></HilltopServer>", "X"), [])
        for text, site in ((self.XML.format(unit="feet"), "Fern at Weir"), (self.XML.format(unit="l/s"), "Other"), ("<html", "X"), ("<HilltopServer><Error>boom</Error></HilltopServer>", "X")):
            with self.assertRaises(s.SourceChanged):
                s.parse_hilltop(text, site)


class CommandLine(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_failures_are_unknown_and_never_empty_success(self):
        for error, code in ((s.nzfetch.Blocked("wall"), 4), (s.nzfetch.FetchError("down"), 5), (s.nzfetch.RateLimited("slow", retry_after="60"), 4)):
            with mock.patch.object(s.nzfetch, "fetch_bytes", side_effect=error):
                for council in ("canterbury", "hawkes-bay", "horizons", "wellington"):
                    got, out, _ = self.run_cli("status", "--council", council, "--site", "Fern", "--json")
                    payload = json.loads(out)
                    self.assertEqual((got, payload["results"], payload["error"]["status"]), (code, [], s.UNKNOWN))
                    self.assertTrue(payload["error"]["council_contact"]["phone"])
                    self.assertIn("Status: UNKNOWN", self.run_cli("status", "--council", council, "--site", "Fern")[2])
                got, out, _ = self.run_cli("status", "--council", "gisborne", "--site", "Te Arai", "--json")
                self.assertEqual({r["status"] for r in json.loads(out)["results"]}, {s.UNKNOWN})

    def test_councils_left_out(self):
        with mock.patch.object(s.nzfetch, "fetch_bytes", side_effect=AssertionError("no request expected")):
            for council in ("tasman", "marlborough"):
                self.assertEqual(self.run_cli("status", "--council", council, "--site", "x", "--json")[0], 7)
            for argv in (("status", "--council", "atlantis", "--site", "x"), ("near", "--council", "canterbury", "--lat", "43", "--lon", "171"), ("near", "--council", "canterbury", "--lat", "nan", "--lon", "171"), ("sites",)):
                self.assertEqual(self.run_cli(*argv)[0], 2, argv)

    def test_ambiguous_and_unknown_sites(self):
        sites = [{"id": "1", "name": "Fern River @ Weir"}, {"id": "2", "name": "Fern River @ Ford"}, {"id": "2A", "name": "Moss Creek"}]
        self.assertEqual(s.resolve_site("fern river at ford", sites)[0]["id"], "2")
        self.assertEqual(s.resolve_site("2a", sites)[1], True)
        self.assertEqual(s.resolve_site("moss", sites)[1], False)
        for query in ("Fern River", "Reed", " "):
            with self.assertRaises(s.BadRequest):
                s.resolve_site(query, sites)

    def test_one_canterbury_site_per_request(self):
        listing = {"features": [{"attributes": {"ReferenceNo": n, "Waterway": "Ashburton River", "Location": p, "ReferenceSystem": "Hydrotel", "IsActive": "Yes"}, "geometry": {"x": 171.7, "y": -43.9}} for n, p in (("68801", "SH1 Bridge"), ("9/9", "Elsewhere"))]}
        with mock.patch.object(s, "fetch_json", side_effect=[listing, {"data": None}]) as fetch:
            self.run_cli("status", "--council", "canterbury", "--site", "9/9", "--json")
        feeds = [c.args[0] for c in fetch.call_args_list if "data.ecan.govt.nz" in c.args[0]]
        self.assertEqual(len(feeds), 1)
        self.assertTrue(feeds[0].endswith("SiteNo=9%2F9"))

    def test_every_answer_carries_the_required_facts(self):
        site_list = s.parse_hawkes_bay(hb([("Fern Stream", "22-12-2026", "150.00 l/s", (("OK", "100"),))]))
        answers = (canterbury(band=None) + s.hawkes_bay_records(site_list, site_list[0], None, NOW)
                   + [Horizons().one(0, flows(1500)), Horizons().one(4)] + Wellington().one("Otakura Stream at Weir", flows(60)) + Gisborne().one(flows(3)) + Gisborne().one(None))
        for answer in answers:
            for field in ("site", "band", "trigger", "reading", "source_url", "council_contact", "not_checked", "status"):
                self.assertIn(field, answer)
            self.assertTrue(answer["trigger"] or answer["trigger_note"] or answer["unknown_reasons"])
            if answer["reading"]:
                self.assertRegex(answer["reading"]["time"], r"\+1[23]:00$")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.print_status(answer)
            text = out.getvalue()
            self.assertIn("section 329", text)
            self.assertIn("scheme", text)
            self.assertIn(answer["council_contact"]["url"], text)
            for phrase in ("can irrigate", "may irrigate", "allowed to irrigate", "ok to irrigate", "safe to"):
                self.assertNotIn(phrase, (text + json.dumps(answer)).lower())


if __name__ == "__main__":
    unittest.main()
