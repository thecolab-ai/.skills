#!/usr/bin/env python3
"""Fonterra's forecast Farmgate Milk Price and how it has moved, read from its media releases."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from releases import ReleaseError, content, current_season, read_all, related, season_name, unread
from source import Answer, Parser, SkillError, fetch, remember, run

SITE = "https://www.fonterra.com"
MEDIA = f"{SITE}/nz/en/our-stories/media"
SITEMAP = f"{SITE}/nz/sitemap.xml"
HOSTS = ("www.fonterra.com",)
PUBLISHER = "Fonterra Co-operative Group Limited"
LICENCE = ("Fonterra's website terms bar reproduction without written permission, except for media releases published in its Newsroom. "
           "Only media releases are used here. The terms do not say whether commercial reuse is allowed.")
KNOWN = Path(__file__).resolve().parents[1] / "references" / "release-dates.json"
FIRST_SEASON = 2021
RELEVANT = re.compile(r"milk-price|forecast|(?:^|-)[fh]y\d\d|(?:^|-)q[1-4](?:-|$)|quarter|interim|results?(?:-|$)|performance|guidance", re.I)
HOUR = 3600
NOTES = (
    "ONE COMPANY'S FORECAST, NOT A PRICE PAID. It covers Fonterra's conventional milk in dollars per kilogram of milksolids (kgMS). Other processors set their own prices.",
    "Organic milk has a separate price and is left out.",
)


def today() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=12)).date().isoformat()


def get(url: str, age: float) -> tuple:
    page = fetch(url, hosts=HOSTS, accept="text/html,application/xml", cache_key=url, max_age=age, timeout=40)
    return page.body.decode("utf-8", "replace"), page


def read_page(slug: str, age: float) -> tuple:
    url = f"{MEDIA}/{slug}.html"
    text, page = get(url, age)
    try:
        release = content(text)
    except ReleaseError as exc:
        raise SkillError(6, f"source format changed: {url}: {exc}") from exc
    remember(url, page)
    return {**release, "url": url, "retrieved_at": page.retrieved_at}, related(text)


def find_releases(start: int) -> tuple:
    """Return every relevant release from the season's opening forecast to its final price."""
    known = json.loads(KNOWN.read_text(encoding="utf-8"))["dates"]
    sitemap, page = get(SITEMAP, 6 * HOUR)
    listed = set(re.findall(r"/nz/en/our-stories/media/([A-Za-z0-9_-]+)\.html", sitemap))
    if len(listed) < 200 or len(listed & set(known)) < 50:
        raise SkillError(6, "source format changed: Fonterra's sitemap no longer lists its media releases")
    remember(SITEMAP, page)
    first, last = f"{start}-05-01", f"{start + 1}-10-31"
    wanted = {s: d for s, d in known.items() if first <= d <= last}
    unknown = {s for s in listed if RELEVANT.search(s) and s not in known}
    warnings = []
    pages: dict = {}
    if last >= today() or not wanted:
        # The sitemap can lag, so also use the newest releases shown beside an article.
        newest = max(known, key=known.get)
        pages[newest], beside = read_page(newest, 6 * HOUR)
        if not beside:
            warnings.append("PARTIAL: Fonterra's list of newest releases could not be read, so a recent change may be missing.")
        elif min(beside.values()) > max(known.values()) and not unknown:
            warnings.append("PARTIAL: more releases have come out than the site lists beside an article, so one may be missing.")
        unknown |= {s for s in beside if RELEVANT.search(s) and s not in known}
        wanted |= {s: d for s, d in beside.items() if s in unknown and first <= d <= last}
    for slug in sorted(set(wanted) | unknown):
        if slug not in pages:
            pages[slug], _ = read_page(slug, 30 * 24 * HOUR)
    chosen = sorted((p for p in pages.values() if first <= p["published"] <= last), key=lambda p: p["published"])
    return chosen, warnings


def records(start: int, newest_only: bool = False) -> tuple:
    chosen, warnings = find_releases(start)
    out: list = []
    for release in chosen:
        read, loose = read_all(release)
        # A figure with no season named could belong to the season that is open or the one just ended.
        maybe = loose and start in (current_season(release["published"]), current_season(release["published"]) - 1)
        if maybe or (start not in read and unread(release, start, not read)):
            warnings.append(f"PARTIAL: the {release['published']} release gives a milk price that could not be matched to a season, so a newer figure may be missing. Read {release['url']}.")
        for item in read.get(start, []):
            out.append({"season": season_name(start), "published": release["published"], "kind": item["kind"], "midpoint": item["midpoint"],
                        "range_low": item["low"], "range_high": item["high"], "unit": "NZ dollars per kgMS", "season_basis": item["season_basis"],
                        "headline": release["title"], "quotes": item["quotes"], "source_url": release["url"], "retrieved_at": release["retrieved_at"],
                        "moved_from": item["moved_from"], "unclear": item["unclear"]})
    unclear = [item["published"] for item in out if item.pop("unclear") and (not newest_only or item is out[-1])]
    warnings += [f"PARTIAL: the {day} release gives figures that do not agree or could not be told apart, so some are left blank. Read its quotes." for day in unclear]
    previous = None
    for item in out:
        came_from = item.pop("moved_from")
        middles = [v for v in came_from if isinstance(v, float)]
        ranges = [v for v in came_from if isinstance(v, tuple)]
        if previous and item["kind"] == "forecast":
            item["change_in_midpoint"] = round(item["midpoint"] - previous["midpoint"], 2) if None not in (item["midpoint"], previous["midpoint"]) else None
            broken = (middles and previous["midpoint"] is not None and previous["midpoint"] not in middles) or (
                ranges and previous["range_low"] is not None and (previous["range_low"], previous["range_high"]) not in ranges
                and (item["range_low"], item["range_high"]) != (previous["range_low"], previous["range_high"]))
            if broken:
                warnings.append(f"CHECK: the {item['published']} release says it moved from figures that do not match the release before it, so one may be missing.")
        elif item["kind"] == "forecast":
            item["change_in_midpoint"] = None
        previous = item
    if any(i["season_basis"] != "named in the release" for i in out):
        warnings.append("Some releases do not name the season next to the figure. The season was worked out from the release date.")
    return out, warnings


def cmd_current(args) -> Answer:
    start = current_season(today())
    found, warnings = records(start, newest_only=True)
    if not found:
        raise SkillError(6, f"no release with a {season_name(start)} forecast could be read. Check {MEDIA}.html")
    result = found[-1]
    if today()[5:7] == "05":
        warnings.append(f"The opening forecast for {season_name(start + 1)} usually comes out in late May: use `history --season {season_name(start + 1)}`.")
    return Answer([result], result["source_url"], result["retrieved_at"], f"media release of {result['published']}", NOTES + tuple(warnings),
                  {"releases_read": len(found), "complete": not any(w.startswith(("PARTIAL", "CHECK")) for w in warnings)})


def cmd_history(args) -> Answer:
    match = re.fullmatch(r"(20\d\d)[/-](?:20)?(\d\d)", args.season.strip())
    if not match or (int(match[1]) + 1) % 100 != int(match[2]):
        raise SkillError(2, "give the season as two years, such as 2026/27")
    start = int(match[1])
    newest = current_season(today()) + (1 if today()[5:7] == "05" else 0)
    if not FIRST_SEASON <= start <= newest:
        raise SkillError(2, f"seasons from {season_name(FIRST_SEASON)} to {season_name(newest)} are covered")
    found, warnings = records(start)
    if not found:
        raise SkillError(6, f"no release with a {season_name(start)} figure could be read")
    if found[0]["published"][:7] not in (f"{start}-05",):
        warnings.append("PARTIAL: the opening forecast was not found.")
    if not any(i["kind"] == "final" for i in found):
        warnings.append("No final price has been announced for this season in the releases read.")
    return Answer(found, f"{MEDIA}.html", min(i["retrieved_at"] for i in found), f"media release of {found[-1]['published']}", NOTES + tuple(warnings),
                  {"releases_returned": len(found), "complete": not any(w.startswith(("PARTIAL", "CHECK")) for w in warnings)})


def build() -> Parser:
    parser = Parser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, handler, text in (("current", cmd_current, "the latest forecast for this season"),
                                ("history", cmd_history, "every published figure for one season, from opening forecast to final price")):
        command = sub.add_parser(name, help=text, description=text)
        command.add_argument("--json", action="store_true", help="emit machine-readable JSON")
        command.set_defaults(run=handler)
        if name == "history":
            command.add_argument("--season", required=True, help="such as 2026/27 (June to May)")
    return parser


def main(argv: list | None = None) -> int:
    return run(build(), f"{MEDIA}.html", PUBLISHER, LICENCE, argv)


if __name__ == "__main__":
    raise SystemExit(main())
