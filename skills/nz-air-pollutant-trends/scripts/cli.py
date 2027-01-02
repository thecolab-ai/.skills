#!/usr/bin/env python3
"""Past NO2 exceedances, and NO2, SO2, CO and ozone trends, at New Zealand monitoring sites, from Stats NZ."""
from __future__ import annotations

import argparse
import re
import sys
import urllib.parse
from typing import Any

from statsnz import (
    ORIGIN, ArgumentParser, Page, SourceError, choose, clean, decode, fold, indicator, load_file, meta_for, number, positive, read_csv,
    result_envelope, run,
)

TOOL_URL = "https://www.stats.govt.nz/tools/environmental-indicators/"
AIR = 1899
POLLUTANTS = {
    "NO2": ("Nitrogen dioxide concentrations", "µg/m³ per year"),
    "SO2": ("Sulphur dioxide concentrations", "µg/m³ per year"),
    "CO": ("Carbon monoxide concentrations", "mg/m³ per year"),
    "ozone": ("Ground-level ozone concentrations", "µg/m³ per year"),
}
STANDARDS = {
    "national": {"file": r"hourly-exceedances", "count": "hours_exceeding_standard", "limit": "nesaq_standard", "unit": "hours",
                 "words": "national standard (NESAQ), 1-hour average"},
    "who": {"file": r"days-above-who", "count": "days_above_guideline", "limit": "who_guideline", "unit": "days", "words": "WHO guideline, 24-hour average"},
}
PLACE = ["site", "site_classification", "council", "airshed"]
NOTES = ["Historical results from a small number of monitoring sites. Not current air quality, a regional average or health advice."]


def limit_text(raw: str) -> str:
    return re.sub(r"^([\d.]+)\s*([um])g/m3$", lambda m: f"{m[1]} {'µ' if m[2] == 'u' else 'm'}g/m³", raw)


def link(page: Page, pattern: str) -> str:
    """The one CSV on the page whose file name matches. The NZTA network file has another shape and is left out."""
    links = {urllib.parse.urljoin(ORIGIN, h) for h in re.findall(r'href="([^"]+\.csv)"', page.text(), re.I)}
    found = [u for u in links if re.search(pattern, u.rsplit("/", 1)[-1], re.I) and "nzta" not in u.lower()]
    if len(found) != 1:
        raise SourceError(6, f"expected one CSV matching {pattern!r} on this page, found {len(found)}; the page has changed", page.url)
    return found[0]


def last_year(page: Page) -> str:
    return page.title[-4:]


def place_filter(args: argparse.Namespace, rows: list[dict[str, str]], url: str) -> list[dict[str, str]]:
    """Keep the asked-for site, council and airshed. A name that is in no row is an input error."""
    for column in ("site", "council", "airshed"):
        wanted = getattr(args, column)
        if wanted:
            names = choose(re.sub(r"\bstreet\b", "St", wanted, flags=re.I), [r[column] for r in rows], column, url)
            rows = [r for r in rows if r[column] in names]
    if not rows:
        raise SourceError(2, "no site fits all of those filters together", url)
    return rows


def paragraphs(page: Page) -> list[tuple[str, str, str]]:
    """(section, lead-in, sentence) from the page's key findings, without chart descriptions."""
    body = re.search(r"<h2[^>]*>\s*Key findings\s*</h2>(.*?)<h2[^>]*>\s*Where this data", page.text(), re.S | re.I)
    if not body:
        raise SourceError(6, "the page no longer has a key findings section; it has changed", page.url)
    text = re.sub(r"<sup>\s*3\s*</sup>", "³", re.sub(r"<sub>\s*2\s*</sub>", "₂", body.group(1)))
    text = re.sub(r"</?(?:strong|b|em|span|sub|sup)\b[^>]*>", "", text)
    out: list[tuple[str, str, str]] = []
    leads: list[str] = []
    pending = section = tag = ""
    for part in re.split(r"(</?(?:p|h3|li|ul|ol)\b[^>]*>)", text):
        if re.match(r"<[uo]l\b", part):
            leads.append(pending)
            pending = ""
        elif re.match(r"</[uo]l\b", part):
            leads = leads[:-1]
        elif re.match(r"</?(?:p|h3|li)\b", part):
            tag = part[:3]
        else:
            said = re.sub(r"\s+([.,;:])", r"\1", clean(part))
            if said and tag == "<h3":
                section = said
            elif said.endswith(":"):
                pending = said
            elif said and "Text alternative" not in said:
                out.append((section, " ".join(x for x in leads if x), said))
    if not out:
        raise SourceError(6, "the key findings section holds no readable findings; the page has changed", page.url)
    return out


def exceedances(args: argparse.Namespace) -> dict[str, Any]:
    page = indicator(AIR, POLLUTANTS["NO2"][0])
    kinds = [args.standard] if args.standard else list(STANDARDS)
    skipped: list[str] = []
    rows, places, urls, retrieved = [], [], [], page.retrieved_at
    have = set()
    for kind in dict.fromkeys([*kinds, "national"]):  # the hourly file lists every site, so it proves a name
        spec = STANDARDS[kind]
        url = link(page, spec["file"])
        item = load_file(url)
        for raw in read_csv(decode(item, url), url, [*PLACE, "year", spec["count"], spec["limit"], "pollutant"], skipped):
            count, year = number(raw[spec["count"]]), number(raw["year"])
            if not isinstance(year, int) or raw["pollutant"] != "NO2":
                skipped.append(" ".join(raw.values())[:80])
                continue
            places.append({**{k: raw[k] for k in PLACE}, "year": year})
            have.add((raw["site"], year, kind))
            if not isinstance(count, int):
                skipped.append(" ".join(raw.values())[:80])
                continue
            if kind in kinds:
                rows.append({**{k: raw[k] for k in PLACE}, "pollutant": "NO2", "year": year, "count": count, "unit": spec["unit"], "standard": kind,
                             "standard_name": spec["words"], "limit": limit_text(raw[spec["limit"]])})
        if kind in kinds:
            urls.append(url)
            retrieved = item.retrieved_at
    if not rows:
        raise SourceError(6, "the exceedance files hold no readable rows", urls[0])
    years = sorted({p["year"] for p in places})
    if args.year and args.year not in years:
        raise SourceError(2, f"year must be one of {', '.join(map(str, years))}", page.url)
    sites = {p["site"] for p in place_filter(args, places, page.url)}
    rows = [r for r in rows if r["site"] in sites and args.year in (None, r["year"])]
    causes = [said for _, _, said in paragraphs(page) if "caused by" in said]
    for row in rows:
        words = row["site"].split()[0]
        said = next((c for c in causes if words in c and str(row["year"]) in c and row["standard"] == "national" and row["count"]), None)
        if said and f"exceedances in {row['year']} were caused" in said:
            row["explanation"] = said.split(" For more information")[0]
    gaps = [{"site": s, "year": y, "standard": k} for k in kinds for s in sorted(sites) for y in years
            if args.year in (None, y) and (s, y, k) not in have]
    warnings = []
    if gaps:
        text = f"{len(gaps)} site-years have no published row and are listed in no_record. A missing row is not a zero."
        warnings.append(text + (" The WHO file lists only sites that went over at least once." if "who" in kinds else ""))
    rows.sort(key=lambda r: (r["site"], r["standard"], r["year"]))
    return result_envelope(rows, meta_for(urls[0], retrieved, str(max(years)), page=page, skipped=skipped, complete=not gaps, no_record=gaps or None,
                                          source_urls=urls, headline=page.headline(), warnings=warnings, notes=NOTES))


def trends(args: argparse.Namespace) -> dict[str, Any]:
    wanted = list(POLLUTANTS) if args.pollutant == "all" else [args.pollutant]
    skipped: list[str] = []
    rows, urls, heads, page, retrieved = [], [], {}, None, None
    for name in wanted:
        title, unit = POLLUTANTS[name]
        page = indicator(AIR, title)
        url = link(page, r"trends-20\d\d-20\d\d")
        item = load_file(url)
        start, end = re.search(r"trends-(20\d\d)-(20\d\d)", url, re.I).groups()
        for raw in read_csv(decode(item, url), url, [*PLACE, "pollutant", "likelihood", "slope", "lower_ci", "upper_ci"], skipped):
            slope, low, high = (number(raw[c]) for c in ("slope", "lower_ci", "upper_ci"))
            if None in (slope, low, high) or fold(raw["pollutant"]) != fold(name):
                skipped.append(" ".join(raw.values())[:80])
                continue
            rows.append({**{k: raw[k] for k in PLACE}, "pollutant": name, "direction": raw["likelihood"], "change_per_year": slope,
                         "confidence_95": {"low": low, "high": high}, "unit": unit, "period": f"{start} to {end}"})
        if not any(r["pollutant"] == name for r in rows):
            raise SourceError(6, f"no readable trends for {name} in the published file", url)
        urls.append(url)
        heads[name] = page.headline()
        retrieved = item.retrieved_at
    latest = max(r["period"][-4:] for r in rows)
    rows = place_filter(args, rows, urls[0])
    if args.direction:
        rows = [r for r in rows if r["direction"].lower() == args.direction]
    return result_envelope(rows, meta_for(urls[0], retrieved, latest, page=page, skipped=skipped, complete=True, source_urls=urls,
                                          headline=heads, notes=NOTES))


def findings(args: argparse.Namespace) -> dict[str, Any]:
    page = indicator(AIR, POLLUTANTS[args.pollutant][0])
    rows = [{"pollutant": args.pollutant, "section": section or None, "about": lead or None, "finding": said} for section, lead, said in paragraphs(page)]
    return result_envelope(rows, meta_for(page.url, page.retrieved_at, last_year(page), page=page, complete=True, headline=page.headline(),
                                          notes=["Sentences are the publisher's own.", *NOTES]))


def show(args: argparse.Namespace, payload: dict[str, Any]):
    for r in payload["results"]:
        if args.command == "exceedances":
            yield f"{r['site']} ({r['site_classification'].lower()}, {r['airshed']}), {r['year']}: {r['count']} {r['unit']} over {r['limit']}, {r['standard_name']}"
            if r.get("explanation"):
                yield f"  Stats NZ: {r['explanation']}"
        elif args.command == "trends":
            ci = r["confidence_95"]
            yield (f"{r['site']} ({r['site_classification'].lower()}, {r['airshed']}) {r['pollutant']}, {r['period']}: {r['direction'].lower()}, "
                   f"{r['change_per_year']} {r['unit']} (95% range {ci['low']} to {ci['high']})")
        else:
            yield (f"[{r['about']}] " if r["about"] else "") + r["finding"]
    for gap in payload["meta"].get("no_record", []):
        yield f"No published row: {gap['site']}, {gap['year']}, {gap['standard']}"


def build() -> argparse.ArgumentParser:
    parser = ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    over = sub.add_parser("exceedances", help="NO2 hours or days over a limit, by site and year")
    over.add_argument("--year", type=positive)
    over.add_argument("--standard", choices=list(STANDARDS), help="national: hours over 200 µg/m³; who: days over 25 µg/m³")
    over.set_defaults(run=exceedances)
    trend = sub.add_parser("trends", help="direction and rate of change at each site")
    trend.add_argument("--pollutant", choices=[*POLLUTANTS, "all"], required=True)
    trend.add_argument("--direction", choices=["increasing", "decreasing", "indeterminate"])
    trend.set_defaults(run=trends)
    said = sub.add_parser("findings", help="the publisher's own key findings")
    said.add_argument("--pollutant", choices=list(POLLUTANTS), required=True)
    said.set_defaults(run=findings)
    for command in (over, trend):
        command.add_argument("--site", help="such as 'Customs St' or Penrose")
        command.add_argument("--council")
        command.add_argument("--airshed")
    for command in (over, trend, said):
        command.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def main(argv: list[str] | None = None) -> int:
    return run(sys.argv[1:] if argv is None else argv, build, TOOL_URL, show)


if __name__ == "__main__":
    raise SystemExit(main())
