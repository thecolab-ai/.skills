#!/usr/bin/env python3
"""Canonical Python CLI for nz-great-rides."""
from __future__ import annotations

import unicodedata
import argparse
import html
from pathlib import Path
import re
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

from provenance import error_envelope, provenance, result_envelope

SOURCE_URL = "https://www.nzcycletrail.com/find-your-ride/23-great-rides"
PUBLISHER = "Ngā Haerenga New Zealand Cycle Trails"
LICENCE = "© Ngā Haerenga New Zealand Cycle Trails, no open licence identified"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    """An argparse failure that can be emitted as a JSON error envelope."""


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise InputError(message)


GRADES = ["Easiest", "Easy", "Intermediate", "Advanced", "Expert"]
EXPECTED = 23
NOTE = ("Directory only. Update date and freshness unknown. Headline grade can differ from "
        "the grade mix. Trail availability and current conditions unknown.")


def fold(s):
    return re.sub(r"\s*/\s*", "/", plain(s))


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def single(pattern, section):
    matches = re.findall(pattern, section, re.S)
    if len(matches) != 1 or not clean(matches[0]):
        raise ValueError("Missing or repeated directory field")
    return clean(matches[0])


def parse(page):
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    if ("</html>" not in page or "\ufffd" in page or re.search(
            r"""rel\s*=\s*['"]?next\b|class="pagination""", page, re.I)):
        raise ValueError("Truncated or paginated directory")
    selectors = re.findall(r'<select name="Trail"[^>]*>(.*?)</select>', page, re.S)
    if len(selectors) != 1:
        raise ValueError("Missing trail selector")
    menu = [(slug, clean(title)) for slug, title in re.findall(
        r'<option value="([a-z0-9-]+)"[^>]*>(.*?)</option>', selectors[0], re.S)]
    cards = page.split('<div class="ride-summary">')[1:]
    if (len(menu) != EXPECTED or len(dict(menu)) != EXPECTED or len(cards) != EXPECTED
            or selectors[0].count("<option") != EXPECTED + 1):
        raise ValueError("Unexpected ride count, check for changes to the directory")
    rows = []
    remaining = dict(menu)
    skipped = []
    for index, card in enumerate(cards, 1):
        try:
            rows.append(parse_card(card, remaining))
        except ValueError as exc:
            header = re.search(r"<h3>(.*?)</h3>", card, re.S)
            label = clean(header[1]) if header else ""
            skipped.append(f"card {index} {label} ({exc})")
    if not rows:
        raise ValueError(f"No readable rides. {skipped[0]}")
    return rows, skipped


def parse_card(card, remaining):
    slug = single(r'<a class="ride-summary__link" href="/find-your-ride/23-great-rides/([a-z0-9-]+)"', card)
    name = single(r'<div class="ride-summary__header-title">\s*<h3>(.*?)</h3>', card)
    if remaining.get(slug) != name:
        raise ValueError("Duplicate ride or disagreement with trail selector")
    region = single(r'ride-summary__details-item--location">\s*<strong>([^<]+)</strong>', card)
    stats = single(r'ride-summary__details-item--distance-duration">\s*<strong>([^<]+)</strong>', card)
    match = re.fullmatch(r"(\d+(?:\.\d+)?)km / (\d.*(?:days?|hours?\)?))", stats)
    if not match or float(match[1]) <= 0:
        raise ValueError("Changed distance or duration units")
    label = single(r'<figcaption class="donut__label">([^<]+)</figcaption>', card)
    detail = single(r'<div class="ride-summary__grade-detail">(.*?)</div>', card)
    parts = re.findall(r"([A-Za-z]+): (\d+)%", detail)
    mix = {grade: int(value) for grade, value in parts}
    if (label not in GRADES or [g for g, _ in parts] != GRADES or sum(mix.values()) != 100
            or detail != " ".join(f"{grade}: {value}%" for grade, value in parts)):
        raise ValueError("Missing or inconsistent grade breakdown")
    experience = re.search(r'ride-summary__details-item--experience">\s*<strong>([^<]+)</strong>', card)
    intro = re.search(r'<div class="ride-summary__intro">\s*<p>(.*?)</p>', card, re.S)
    alert = re.match(r"TRAIL ALERT\b", clean(intro[1]), re.I) if intro else None
    # A rejected card must not consume the selector entry for a later valid one.
    del remaining[slug]
    return dict(ride=name, region=region, distance_km=float(match[1]), riding_time=match[2],
                headline_grade=label, grade_percent=mix, ride_url=SOURCE_URL + "/" + slug,
                experience=clean(experience[1]) if experience else None,
                alert_label=alert[0] if alert else None)


def read(argv):
    meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
    parser = ArgumentParser(description="New Zealand Great Rides directory", allow_abbrev=False)
    parser.add_argument("--trail", help="part of a ride name")
    parser.add_argument("--region", help="part of the displayed location")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        filters = {"ride": args.trail, "region": args.region}
        terms = {key: fold(v) for key, v in filters.items() if v is not None}
        if any(not any(c.isalnum() for c in term) for term in terms.values()):
            raise InputError("Supply text for each filter")
        trail = terms.get("ride", "")
        alias = re.sub(r"\balps to ocean\b", "alps 2 ocean", trail)
        region = terms.get("region", "")
        raw, _, final = nzfetch.fetch_bytes(SOURCE_URL, timeout=18, max_bytes=700_000,
                                           expect_json=False, allowed_hosts={"www.nzcycletrail.com"})
        if final.removesuffix("/") != SOURCE_URL:
            raise ValueError("Unexpected directory redirect")
        page = raw.decode("utf-8")
        meta = provenance(SOURCE_URL, PUBLISHER, licence=LICENCE)
        rows, skipped = parse(page)
        meta.update(updated_at=None, scope=NOTE, total=len(rows) + len(skipped), paging_complete=True,
                    partial=bool(skipped), skipped=len(skipped))
        if skipped:
            meta["warning"] = f"Skipped {len(skipped)}: " + ", ".join(skipped)
        results = [r for r in rows if region in fold(r["region"])
                   and (trail in fold(r["ride"]) or alias in fold(r["ride"]))]
        if not results and skipped:
            raise ValueError("Cannot verify filtered rides. " + meta["warning"])
        if not results:
            raise InputError("No matching Great Ride, check the trail and region")
        meta["returned"] = len(results)
        return result_envelope(results, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Invalid Great Rides page: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{PUBLISHER} | {SOURCE_URL} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total']} rides on one page | {NOTE}")
        if meta["skipped"]:
            print(meta["warning"])
        for r in data["results"]:
            print(f"{r['ride']} | {r['region']} | {r['distance_km']:g} km | {r['riding_time']}")
            mix = ", ".join(f"{g} {p}%" for g, p in r["grade_percent"].items())
            print(f"Label {r['headline_grade']} | {mix}")
            if r["experience"]:
                print(r["experience"])
            if r["alert_label"]:
                print(r["alert_label"], "on directory card. See linked ride for details.")
            print(r["ride_url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
