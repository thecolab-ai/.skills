#!/usr/bin/env python3
"""Offline tests using synthetic releases that copy the shapes of wording Fonterra uses."""
import contextlib
import io
import json
import unittest
from unittest import mock

import cli
import source
from releases import ReleaseError, content, read_release, related
from source import Page, SkillError

NOW = "2026-12-22T00:00:00Z"
TILE = '<div class="fonterraRelatedStories__tile"><a href="https://www.fonterra.com/nz/en/our-stories/media/{slug}.html"><p>{slug}</p><li class="small"> {day} </li></a></div>'


def release(date: str, title: str, *lines: str, beside: tuple = ()) -> str:
    tiles = "".join(TILE.format(slug=s, day=d) for s, d in beside)
    body = "".join(f"<p>{line}</p>" for line in lines)
    return (f'<meta property="og:title" content="{title}"/><meta class="swiftype" name="published_at" data-type="date" content="{date}T06:30:00"/>'
            f'<nav>menu $1.00</nav><div class="newDawnArticleHeader__content"><h1>{title}</h1>{body}</div><div class="fonterraRelatedStories">{tiles}</div>')


def figures(date: str, title: str, *lines: str) -> dict:
    got = read_release(content(release(date, title, *lines)))
    return {(season, i["kind"]): (i["midpoint"], i["low"], i["high"]) for season, items in got.items() for i in items}


class WordingTests(unittest.TestCase):
    def test_new_figures_are_kept_and_old_ones_dropped(self):
        for line in ("The midpoint moved from $9.75 per kgMS to $10.10 per kgMS, with the forecast range moving from $9.00 - $10.50 per kgMS to $9.60 - $10.60 per kgMS.",
                     "The 2026/27 season forecast Farmgate Milk Price range is NZ$9.60–$10.60 per kgMS, up from NZ$9.00–$10.50 per kgMS, with a midpoint of $10.10.",
                     "Forecast Farmgate Milk Price range cut from $9.00 - $10.50 per kgMS, with a midpoint of $9.75, to NZ$9.60 - $10.60 per kgMS, with a midpoint of $10.10.",
                     "It changed its forecast Farmgate Milk Price range of $9.00 - $10.50 per kgMS to $9.60 - $ 10.60 per kgMS, with a midpoint of $10.10."):
            self.assertEqual(figures("2026-11-20", "2026/27 forecast Farmgate Milk Price", line), {(2026, "forecast"): (10.1, 9.6, 10.6)}, line)

    def test_two_seasons_in_one_release(self):
        got = figures("2026-05-28", "Q3 update", "2025/26 season forecast Farmgate Milk Price narrows: NZ $9.60-$9.80 per kgMS, from $9.40-$10.00, with the midpoint unchanged at $9.70 per kgMS",
                      "Opening 2026/27 season forecast Farmgate Milk Price of $9.75 within a range of $8.00 - $11.00 per kgMS",
                      "The Farmgate Milk Price midpoint for the current season is unchanged at $9.70 per kgMS.")
        self.assertEqual(got, {(2025, "forecast"): (9.7, 9.6, 9.8), (2026, "forecast"): (9.75, 8.0, 11.0)})

    def test_other_money_is_ignored(self):
        got = figures("2026-09-24", "Annual results", "2025/26 final Farmgate Milk Price: $9.69 per kgMS", "2025/26 final Organic Milk Price: $14.13 per kgMS",
                      "The milk price returned $15.3 billion in the 2025/26 season.", "Operating profit was $19 million after the higher milk price.",
                      "The 2025/26 milk price range traded over US$4,350 per tonne.", "2026/27 forecast Farmgate Milk Price: $9.50 per kgMS, with a range of $8.50 - $10.50 per kgMS",
                      "The 2026/27 advance rate of $6.00 per kgMS is unchanged and the forecast Farmgate Milk Price midpoint is $9.50.")
        self.assertEqual(got, {(2025, "final"): (9.69, None, None), (2026, "forecast"): (9.5, 8.5, 10.5)})

    def test_unclear_wording_gives_no_figure(self):
        got = figures("2026-11-20", "2026/27 forecast Farmgate Milk Price", "The 2026/27 forecast Farmgate Milk Price midpoint is $9.50 per kgMS.",
                      "The 2026/27 forecast Farmgate Milk Price midpoint is $9.80 per kgMS.")
        self.assertEqual(got, {(2026, "forecast"): (None, None, None)})
        self.assertEqual(figures("2026-11-20", "2026/27 forecast", "Forecast Farmgate Milk Price range: $9.00 - $10.00 per kgMS with a midpoint of $12.00 per kgMS"),
                         {(2026, "forecast"): (None, None, None)})
        # In the changeover months an unnamed season could be either one.
        self.assertEqual(figures("2026-08-20", "Update", "The forecast Farmgate Milk Price midpoint is $9.50 per kgMS."), {})

    def test_changed_page_fails(self):
        page = release("2026-11-20", "T", "x")
        for old in ("published_at", "og:title", "newDawnArticleHeader__content"):
            with self.assertRaises(ReleaseError):
                content(page.replace(old, "gone"))

    def test_related_list(self):
        self.assertEqual(related(release("2026-11-20", "T", beside=(("a-b", "03 December 2026"),))), {"a-b": "2026-12-03"})


class CommandTests(unittest.TestCase):
    known = {f"old-{i}": "2015-01-01" for i in range(60)} | {"open": "2026-05-28", "cut": "2026-07-13"}

    def run_cli(self, *arguments: str, extra: tuple = (), pages: dict | None = None, listed: int = 200, day: str = "2026-12-22") -> tuple:
        site = {"open": release("2026-05-28", "Opening", "Opening 2026/27 season forecast Farmgate Milk Price of $9.75 within a range of $8.00 - $11.00 per kgMS"),
                "cut": release("2026-07-13", "Cut", "The 2026/27 forecast Farmgate Milk Price midpoint moves from $9.75 per kgMS to $9.25 per kgMS.", beside=(("cut", "13 July 2026"), *extra)),
                **(pages or {})}

        def fetch(url, **_):
            if url == cli.SITEMAP:
                return Page("".join(f"<loc>https://www.fonterra.com/nz/en/our-stories/media/{s}.html</loc>" for s in [*self.known, *(f"n{i}" for i in range(listed))]).encode(), NOW)
            return Page(site[url.rsplit("/", 1)[1][:-5]].encode(), NOW)

        out = io.StringIO()
        with mock.patch.object(cli, "fetch", fetch), mock.patch.object(cli, "remember"), mock.patch.object(cli, "today", return_value=day), \
                mock.patch.object(cli.Path, "read_text", return_value=json.dumps({"dates": self.known})), contextlib.redirect_stdout(out):
            code = cli.main([*arguments, "--json"])
        return code, json.loads(out.getvalue())

    def test_history_and_current(self):
        code, got = self.run_cli("history", "--season", "2026/27")
        self.assertEqual((code, got["meta"]["complete"]), (0, True))
        self.assertEqual([(r["midpoint"], r["change_in_midpoint"]) for r in got["results"]], [(9.75, None), (9.25, -0.5)])
        self.assertTrue(got["meta"]["notes"][0].startswith("ONE COMPANY'S FORECAST"))
        code, got = self.run_cli("current")
        self.assertEqual((got["results"][0]["midpoint"], got["results"][0]["published"], len(got["results"])), (9.25, "2026-07-13", 1))
        self.assertTrue(got["results"][0]["quotes"])

    def test_newest_release_is_found_beside_an_article(self):
        lift = release("2026-11-20", "Lift", "The 2026/27 forecast Farmgate Milk Price midpoint moves from $9.25 per kgMS to $9.60 per kgMS.")
        got = self.run_cli("current", extra=(("milk-price-lift", "20 November 2026"),), pages={"milk-price-lift": lift})[1]
        self.assertEqual(got["results"][0]["midpoint"], 9.6)

    def test_gap_between_releases_is_flagged(self):
        lift = release("2026-11-20", "Lift", "The 2026/27 forecast Farmgate Milk Price midpoint moves from $9.40 per kgMS to $9.60 per kgMS.")
        got = self.run_cli("history", "--season", "2026/27", extra=(("milk-price-lift", "20 November 2026"),), pages={"milk-price-lift": lift})[1]
        self.assertFalse(got["meta"]["complete"])
        self.assertIn("CHECK", " ".join(got["meta"]["notes"]))

    def test_release_that_cannot_be_read_is_flagged(self):
        beside = (("milk-price-lift", "20 November 2026"),)
        for line in ("The 2026/27 forecast Farmgate Milk Price midpoint is now $10.20 per kgMS, against $9.69 per kgMS for 2025/26.",
                     "Farmers in the 2026/27 season can now expect a milk price midpoint of $10.20 per kgMS, up on the $9.69 final for 2025/26."):
            for command in (("current",), ("history", "--season", "2026/27")):
                got = self.run_cli(*command, extra=beside, pages={"milk-price-lift": release("2026-11-20", "Update", line)})[1]
                self.assertEqual((got["results"][-1]["midpoint"], got["meta"]["complete"]), (9.25, False))
                self.assertIn("PARTIAL: the 2026-11-20 release", " ".join(got["meta"]["notes"]))
        for line in ("The 2026/27 organic milk price midpoint is $14.10 per kgMS.", "The milk price returned $15.3 billion in the 2026/27 season.", "The 2025/26 final Farmgate Milk Price is $9.69 per kgMS."):
            got = self.run_cli("current", extra=beside, pages={"milk-price-lift": release("2026-11-20", "Update", line)})[1]
            self.assertIs(got["meta"]["complete"], True, line)

    def test_release_with_conflicting_figures_is_not_complete(self):
        """Regression: a release whose midpoints disagreed came back blank but was called complete."""
        lines = [f"The 2026/27 forecast Farmgate Milk Price midpoint is ${price} per kgMS." for price in ("9.50", "9.80")]
        ranged = ["2026/27 forecast Farmgate Milk Price range is $9.00 - $10.00 per kgMS."]
        for body, complete in ((lines, False), (ranged, True), (ranged + lines, False)):
            pages = {"milk-price-lift": release("2026-11-20", "Update", *body)}
            for command in (("current",), ("history", "--season", "2026/27")):
                got = self.run_cli(*command, extra=(("milk-price-lift", "20 November 2026"),), pages=pages)[1]
                self.assertEqual((got["results"][-1]["midpoint"], got["meta"]["complete"]), (None, complete), (command, body))
                self.assertNotIn("unclear", got["results"][-1])
                self.assertEqual("do not agree" in " ".join(got["meta"]["notes"]), not complete)
        # An older unclear release does not make the newest figure incomplete.
        pages = {"open": release("2026-05-28", "Opening", *lines)}
        self.assertTrue(self.run_cli("current", pages=pages)[1]["meta"]["complete"])
        self.assertFalse(self.run_cli("history", "--season", "2026/27", pages=pages)[1]["meta"]["complete"])

    def test_unnamed_forecast_beside_another_season_is_flagged(self):
        beside = (("milk-price-lift", "21 August 2026"),)
        forecast, final = "The forecast Farmgate Milk Price midpoint is $9.90 per kgMS.", "The final 2025/26 Farmgate Milk Price is $10.00 per kgMS."
        for lines in ((forecast, final), (final, forecast), (forecast,)):
            got = self.run_cli("current", extra=beside, pages={"milk-price-lift": release("2026-08-21", "Farmgate Milk Price update", *lines)})[1]
            self.assertEqual((got["results"][0]["midpoint"], got["meta"]["complete"]), (9.25, False), lines)
            self.assertIn("PARTIAL: the 2026-08-21 release", " ".join(got["meta"]["notes"]))
        named = forecast.replace("The forecast", "The 2026/27 forecast")
        this_season = forecast.replace("is $9.90", "for this season is $9.90")
        for lines in ((named, final), (final, named), (named, final, this_season)):
            got = self.run_cli("current", extra=beside, pages={"milk-price-lift": release("2026-08-21", "Farmgate Milk Price update", *lines)})[1]
            self.assertEqual((got["results"][0]["midpoint"], got["meta"]["complete"]), (9.9, True), lines)

    def test_unnamed_forecast_is_not_resolved_by_another_seasons_final(self):
        beside = (("milk-price-lift", "21 August 2026"),)
        forecast = "The forecast Farmgate Milk Price midpoint is $9.90 per kgMS."
        for headline in ("Farmgate Milk Price update", "2025/26 final Farmgate Milk Price"):
            for amount in ("9.90", "10.00"):
                final = f"The final 2025/26 Farmgate Milk Price is ${amount} per kgMS."
                for lines in ((forecast, final), (final, forecast)):
                    with self.subTest(headline=headline, lines=lines):
                        august = release("2026-08-21", headline, *lines)
                        code, got = self.run_cli("current", extra=beside, pages={"milk-price-lift": august})
                        self.assertEqual(code, 0)
                        self.assertEqual((got["results"][0]["midpoint"], got["results"][0]["published"]), (9.25, "2026-07-13"))
                        self.assertFalse(got["meta"]["complete"])
                        self.assertIn("PARTIAL: the 2026-08-21 release", " ".join(got["meta"]["notes"]))

    def test_equal_prices_with_named_seasons_are_kept_separately(self):
        got = figures("2026-08-21", "Farmgate Milk Price update", "The 2026/27 forecast Farmgate Milk Price midpoint is $9.90 per kgMS.",
                      "The final 2025/26 Farmgate Milk Price is $9.90 per kgMS.")
        self.assertEqual(got, {(2026, "forecast"): (9.9, None, None), (2025, "final"): (9.9, None, None)})

    def test_failures(self):
        self.assertEqual(self.run_cli("current", listed=0)[0], 6)
        self.assertEqual(self.run_cli("current", pages={"cut": "<html>changed</html>"})[0], 6)
        for season in ("2026", "2026/28", "2019/20", "2027/28"):
            self.assertEqual(self.run_cli("history", "--season", season)[0], 2, season)
        # A new season with no release yet is an error, not an old figure.
        self.assertEqual(self.run_cli("current", day="2027-06-02")[0], 6)
        with mock.patch.object(source.nzfetch, "fetch_bytes", side_effect=source.nzfetch.Blocked("wall")), \
                mock.patch.object(source, "_cache_file", return_value=source.Path("/nonexistent/x")), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(["current", "--json"]), 4)
        self.assertEqual(json.loads(out.getvalue())["results"], [])


def passed() -> bool:
    suite = unittest.defaultTestLoader.loadTestsFromName(__name__)
    out = io.StringIO()
    result = unittest.TextTestRunner(stream=out).run(suite)
    if not result.wasSuccessful():
        import sys
        print(out.getvalue(), file=sys.stderr)
    return result.wasSuccessful() and result.testsRun > 0


if __name__ == "__main__":
    unittest.main()
