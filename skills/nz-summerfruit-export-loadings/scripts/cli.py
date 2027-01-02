#!/usr/bin/env python3
"""Summerfruit NZ weekly export loadings of cherries and stonefruit."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

import skill_base as base
from skill_base import Answer, ArgumentParser, SkillError

SKILL = "nz-summerfruit-export-loadings"
PAGE = "https://www.summerfruitnz.co.nz/industry/market-data"
HOSTS = ("www.summerfruitnz.co.nz",)
PUBLISHER = "Summerfruit New Zealand"
LICENCE = "© Summerfruit NZ, all rights reserved, no open licence identified"
FRUIT = ["Cherries", "Apricots", "Nectarines", "Peaches", "Plums"]
NOTE = "Kilograms loaded for export. Not total harvest, production or domestic sales."
STALE_DAYS = 14


def short_date(text: str, label: str) -> date:
    found = re.search(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})\b", text)
    try:
        day, month, year = (int(part) for part in found.groups())
        return date(year + 2000 if year < 100 else year, month, day)
    except (AttributeError, ValueError):
        raise SkillError(6, f"No readable date in the heading {label!r}: {text[:80]!r}") from None


def kilograms(text: str) -> int | None:
    """A published number, or None for a blank cell. A blank is not a published zero."""
    if text in ("", "-", "–"):
        return None
    if not re.fullmatch(r"-?\d{1,3}(?:,\d{3})*|-?\d+", text):
        raise ValueError(text)
    return int(text.replace(",", ""))


def fruit_name(text: str) -> str | None:
    key = base.plain(text)
    return next((name for name in FRUIT if key and key in (name.lower(), name.lower()[:-1])), "Cherries" if key == "cherry" else None)


def parse(page: Any, url: str) -> dict[str, Any]:
    lines = [base.words(n) for n in page.root.walk() if n.tag in ("p", "h1", "h2", "h3", "h4", "h5")]
    heading = next((m for line in lines if (m := re.search(r"export sales\s+(20\d\d)\s*[-–/]\s*(\d\d)\s*\((.*?)\)", line, re.I))), None)
    if not heading or not base.plain(heading[3]).startswith("kg"):
        raise SkillError(6, "The season heading with its kilogram unit has changed")
    found: dict[str, Any] = {"season": f"{heading[1]}-{heading[2]}", "url": url, "warnings": [], "skipped": [],
                             "destinations": {}, "weekly": {}, "total": {}}
    for line in lines:
        if "data_date" not in found and re.search(r"data collected as at", line, re.I):
            found["data_date"] = short_date(line, "Data collected as at")
        if "week_ending" not in found and re.search(r"week ending", line, re.I):
            found["week_ending"] = short_date(line, "week ending")
    if "data_date" not in found or "week_ending" not in found:
        raise SkillError(6, "The 'Data collected as at' or 'week ending' date is missing")

    def skip(table: str, fruit: str | None, message: str) -> None:
        """Leave one record out, and remember which table and fruit that affects (None for every fruit)."""
        found["warnings"].append((table, fruit, message))
        found["skipped"].append((table, fruit))

    def cell(text: str, table: str, name: str, where: str) -> int | None:
        try:
            return kilograms(text)
        except ValueError:
            skip(table, name, f"Unreadable figure {text[:30]!r} left out: {name}, {where}")
            return None

    for node in page.find("table"):
        rows = [r for r in base.grid(node) if any(r)]
        if len(rows) < 2:
            continue
        header = [base.plain(c) for c in rows[0]]
        names = {i: fruit_name(c) for i, c in enumerate(rows[0]) if fruit_name(c)}
        if len(names) >= 3 and not found["destinations"]:
            for row in rows[1:]:
                label = row[0]
                if not label or len(row) != len(header):
                    skip("destinations", None, f"Skipped an odd destination row: {' | '.join(row)[:80]!r}")
                    continue
                values = {name: cell(row[i], "destinations", name, label) for i, name in names.items()}
                if base.plain(label) == "total":
                    found["total"] = values
                else:
                    found["destinations"][label] = values
        elif "loaded this week" in header and "loaded ytd" in header:
            week, ytd = header.index("loaded this week"), header.index("loaded ytd")
            before = next((i for i, c in enumerate(header) if re.fullmatch(r"20\d\d \d\d ytd", c)), None)
            change = next((i for i, c in enumerate(header) if c.startswith("ytd change")), None)
            if before is None or change is None:
                raise SkillError(6, "The previous-season comparison columns have changed")
            found["previous"] = rows[0][before].split()[0]
            for row in rows[1:]:
                name = fruit_name(row[0])
                if not name or len(row) != len(header):
                    skip("loadings", None, f"Skipped an odd weekly row: {' | '.join(row)[:80]!r}")
                    continue
                found["weekly"][name] = {
                    "loaded_this_week_kg": cell(row[week], "loadings", name, "this week"),
                    "season_to_date_kg": cell(row[ytd], "loadings", name, "season to date"),
                    "previous_season_to_date_kg": cell(row[before], "loadings", name, "previous season"),
                    "published_change_kg": cell(row[change], "loadings", name, "change")}
    if not found["destinations"] or not found["weekly"]:
        raise SkillError(6, "The destination table or the weekly loadings table is missing or has changed")
    check(found)
    return found


def check(found: dict[str, Any]) -> None:
    """Say where the source does not agree with itself. Its own figures are never altered."""
    if not found["total"]:
        found["warnings"].append(("destinations", None, "The source shows no total row for destinations"))
    for name, week in found["weekly"].items():
        now, before, change = (week[k] for k in ("season_to_date_kg", "previous_season_to_date_kg", "published_change_kg"))
        if None not in (now, before, change) and now - before != change:
            found["warnings"].append(("loadings", name, f"{name}: the published change {change:,} kg is not the difference of the published totals"))
        total = found["total"].get(name)
        if None not in (total, now) and total != now:
            found["warnings"].append(("destinations", name, f"{name}: the destination total {total:,} kg differs from the season to date {now:,} kg"))
    for name, total in found["total"].items():
        parts = sum(v[name] or 0 for v in found["destinations"].values())
        if total is not None and parts != total:
            found["warnings"].append(("destinations", name, f"{name}: the listed destinations add to {parts:,} kg but the published total is {total:,} kg"))


def season_links(page: Any) -> dict[str, str]:
    """Earlier seasons linked from the current page. Their addresses are not predictable."""
    links: dict[str, str] = {}
    for node in page.find("a[href]"):
        named = re.fullmatch(r"(20\d\d)\s*[-–/]\s*(\d\d) season", base.plain(base.words(node)).replace(" ", "-", 1))
        target = base.absolute(PAGE, node.get("href"))
        if named and target.startswith(PAGE + "/"):
            links.setdefault(f"{named[1]}-{named[2]}", target)
    return links


def load(season: str | None) -> dict[str, Any]:
    page = base.fetch_page(PAGE, HOSTS)
    if season is None:
        return parse(page, PAGE)
    asked = re.fullmatch(r"(20\d\d)\s*[-–/]\s*(?:20)?(\d\d)", season.strip())
    if not asked or int(asked[2]) != (int(asked[1]) + 1) % 100:
        raise SkillError(2, f"--season {season!r} is not a season such as 2025-26")
    wanted = f"{asked[1]}-{asked[2]}"
    links = season_links(page)
    if wanted in links:
        found = parse(base.fetch_page(links[wanted], HOSTS), links[wanted])
        if found["season"] != wanted:
            raise SkillError(6, f"The page linked as {wanted} shows season {found['season']}")
        return found
    current = parse(page, PAGE)
    if current["season"] == wanted:
        return current
    raise SkillError(2, f"No season {wanted} on the site. It lists: {', '.join([current['season'], *links])}")


def answer(found: dict[str, Any], results: list[dict[str, Any]], latest: date, table: str, wanted: list[str], **extra: Any) -> Answer:
    warnings = [text for t, fruit, text in found["warnings"] if t == table and (fruit is None or fruit in wanted)]
    age = (base.today() - latest).days
    if found["url"] == PAGE and age > STALE_DAYS:
        warnings.insert(0, f"The newest figures are {age} days old. Loadings are updated weekly only in the export season")
    if latest > base.today():
        warnings.insert(0, f"The source dates these figures {latest}, which is in the future")
    return Answer(results, source_url=found["url"], latest_data=latest.isoformat(), warnings=warnings,
                  skipped=sum(t == table and (f is None or f in wanted) for t, f in found["skipped"]),
                  season=found["season"], unit="kg", notice=NOTE, **extra)


def fruits(args: Any) -> list[str]:
    if args.fruit is None:
        return FRUIT
    name = fruit_name(args.fruit)
    if not name:
        raise SkillError(2, f"Unknown fruit {args.fruit!r}. The source covers: {', '.join(FRUIT)}")
    return [name]


def loadings(args: Any) -> Answer:
    wanted, found = fruits(args), load(args.season)
    rows = [{"fruit": name, "season": found["season"], "week_ending": found["week_ending"].isoformat(),
             **found["weekly"][name], "previous_season": found["previous"]}
            for name in wanted if name in found["weekly"]]
    missing = [name for name in wanted if name not in found["weekly"]]
    if not rows:
        raise SkillError(6, f"The weekly table has no readable row for {', '.join(missing)}")
    if missing:
        found["warnings"].append(("loadings", None, f"No weekly row for {', '.join(missing)}"))
    return answer(found, rows, found["week_ending"], "loadings", wanted)


def destinations(args: Any) -> Answer:
    wanted, found = fruits(args), load(args.season)
    places = list(found["destinations"])
    if args.destination:
        places = [base.pick(args.destination, places, "destination")]
    rows = [{"destination": place, "season": found["season"], "as_at": found["data_date"].isoformat(),
             "loaded_season_to_date_kg": {n: found["destinations"][place].get(n) for n in wanted}} for place in places]
    listed = len(rows)
    if not args.destination and not args.all:
        rows = [r for r in rows if any(v is not None for v in r["loaded_season_to_date_kg"].values())]
    return answer(found, rows, found["data_date"], "destinations", wanted, destinations_listed=len(found["destinations"]),
                  blank_destinations_hidden=listed - len(rows),
                  published_total_kg={n: found["total"].get(n) for n in wanted},
                  blank_cells="null means the source left the cell blank. It publishes no reason",
                  empty="The source shows no loadings for any destination yet.")


def seasons(_args: Any) -> Answer:
    page = base.fetch_page(PAGE, HOSTS)
    current = parse(page, PAGE)
    rows = [{"season": current["season"], "url": PAGE, "current": True}]
    rows += [{"season": name, "url": url, "current": False} for name, url in season_links(page).items() if name != current["season"]]
    return Answer(rows, source_url=PAGE, latest_data=current["data_date"].isoformat())


def build() -> ArgumentParser:
    parser = ArgumentParser(prog="cli.py", description="Summerfruit NZ export loadings in kilograms")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run, text in (("loadings", loadings, "this week, season to date and the previous season, by fruit"),
                            ("destinations", destinations, "season-to-date kilograms by destination"),
                            ("seasons", seasons, "seasons the site links")):
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(run=run)
        command.add_argument("--json", action="store_true", help="machine-readable output")
        if name != "seasons":
            command.add_argument("--fruit", help="cherries, apricots, nectarines, peaches or plums")
            command.add_argument("--season", help="for example 2025-26. Default: the current page")
        if name == "destinations":
            command.add_argument("--destination", help="one destination as the source names it, such as Taiwan")
            command.add_argument("--all", action="store_true", help="also list destinations that are blank")
    return parser


def main(argv: list[str] | None = None) -> int:
    return base.run(argv, build, skill=SKILL, source_url=PAGE, publisher=PUBLISHER, licence=LICENCE)


if __name__ == "__main__":
    raise SystemExit(main())
