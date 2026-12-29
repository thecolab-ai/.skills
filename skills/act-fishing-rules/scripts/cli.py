#!/usr/bin/env python3
"""Read ACT recreational fishing rules with water and protection context."""
import argparse
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html


HOST = "www.act.gov.au"
URL = f"https://{HOST}/environment/animals-and-plants/animals/wildlife-management/fish/recreational-fishing-in-the-act"
OWNER = "ACT Government"
LICENCE = "© Australian Capital Territory. CC BY 4.0 unless excepted. See ACT copyright notice."
NOTE = ("ACT guide only. Read water restrictions alongside each species, including catch-and-release zones. "
        "Current local closures and legal position unknown. Googong Reservoir has separate NSW rules.")
SECTIONS = ["Open Waters", "Trout Waters", "ACT Prohibited Waters", "Googong Reservoir",
            "Protected species", "Recreational species", "Pest Species", "Yabbies"]
LIMITS = ["Species", "Size", "Limit (per day)", "Fishing season"]
TABLE = r"<table\b[^>]*>.*?</table>"
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|line-through|\ufffd|\shidden\b|display\s*:\s*none"
                       r"|visibility\s*:\s*(?:hidden|collapse)", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    value = value.replace("<li>", " • ")
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def labels(cell, name):
    """Alternative names printed in the guide's species image text."""
    names = []
    for alt in re.findall(r'<img\b[^>]*\balt="([^"]+)"', cell):
        label, separator, detail = html.unescape(alt).partition(" - ")
        if separator and label.strip() and plain(label) not in plain(name):
            names.append(label.strip())
        names.extend(re.findall(r'commonly known as "([^",]+),?"', detail))
    if plain(name) == "trout (brown or rainbow)":
        names.extend(["Brown Trout", "Rainbow Trout"])
    return list(dict.fromkeys(names))


def table(markup, headers, count, category=None):
    if re.search("rowspan|colspan", markup) or markup.count("<tr") != count + 1:
        raise ValueError("Changed species table layout")
    rows = re.findall(r"<tr>(.*?)</tr>", markup, re.S)
    if (len(rows) != count + 1 or
            [text(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", rows[0], re.S)] != headers):
        raise ValueError("Incomplete table or changed columns")
    if WITHDRAWN.search(rows[0]) or WITHDRAWN.search(re.sub(r"<tr>.*?</tr>", "", markup, flags=re.S)):
        raise ValueError("Invalid table or column headings")
    results = []
    for pos, row in enumerate(rows[1:], 1):
        raw = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)
        cells = [text(x) for x in raw]
        if (len(cells) != len(headers) or row.count("<td") != len(cells) or not all(cells)
                or WITHDRAWN.search(row)):
            if category is None:
                raise ValueError("Incomplete cod comparison")
            name = cells[0] if cells and cells[0] else f"{category} row {pos}"
            results.append(dict(species=name, category=category, error=f"Skipped {name}: incomplete or withdrawn row"))
        elif category is None:
            results.append(cells)
        else:
            record = dict(species=cells[0], category=category, aliases=labels(raw[0], cells[0]))
            if headers == LIMITS:
                record.update(size=cells[1], daily_limit=cells[2], fishing_season=cells[3])
            else:
                record["description"] = cells[1]
            results.append(record)
    return results


def parse(page, today):
    page = visible_html(page)
    if ("</html>" not in page or "\ufffd" in re.sub(TABLE, "", page, flags=re.S)
            or re.search(r"""\brel\s*=\s*['"]?next\b""", page, re.I)
            or page.count(">Recreational fishing in the ACT</h1>") != 1):
        raise ValueError("Incomplete or unexpected ACT fishing page")
    stamp, = re.findall(r"Last updated: (\d{1,2} [A-Za-z]+ \d{4})", page)
    day = datetime.strptime(stamp, "%d %B %Y").date()
    if day > today:
        raise ValueError("Future page date")
    (areas, species, rules), = re.findall(
        r"<h2>Where you can and can't fish in the ACT</h2>(.*?)<h2>Species found in the ACT</h2>"
        r"(.*?)<h2>General rules and regulations</h2>(.*?)<h2>Ethical fishing practices</h2>", page, re.S)
    map_url, = re.findall(r'href="(https://www\.act\.gov\.au/__data/assets/image/[^"]+\.jpg)"', areas)
    parts = re.split(r'<h3 class="act-h5">(.*?)</h3>', areas + species, flags=re.S)
    if parts[1::2] != SECTIONS or (areas + species).count("<table") != 4:
        raise ValueError("Changed water or species sections")
    context = {}
    blocks = dict(zip(SECTIONS, parts[2::2]))
    for key, min_items in zip(SECTIONS, [12, 17, 5, 0, 0, 0, 0, 0]):
        body = re.sub(TABLE, "", blocks[key], flags=re.S)
        if body.count("<li>") < min_items or not text(body) or body.count("<p>") != body.count("</p>"):
            raise ValueError("Incomplete ACT restrictions")
        context[key] = text(body)
    if ("Catch-and-Release Zone" not in context["Open Waters"] or "closed season" not in context["Trout Waters"]
            or "NSW" not in context["Googong Reservoir"] or "prohibited" not in context["Yabbies"]
            or "illegal" not in context["Protected species"] or "illegal" not in text(rules)):
        raise ValueError("Missing water, gear or protection notes")
    context["General rules and regulations"] = text(rules)
    if WITHDRAWN.search(re.sub(TABLE, "", areas + species + rules, flags=re.S)):
        raise ValueError("Withdrawn wording in rules or species tables")
    protected, comparison = re.findall(TABLE, blocks["Protected species"], re.S)
    rows = table(protected, ["Species", "Description"], 7, "Protected species")
    trout, murray = table(comparison, ["Species", "Status", "Description"], 2)
    if (plain(trout[0].partition("(")[0]) != "trout cod" or plain(murray[0].partition("(")[0]) != "murray cod"
            or trout[0] not in [r["species"].rstrip("*") for r in rows] or trout[1] != "Protected species"
            or not murray[1].startswith("Recreational species")):
        raise ValueError("Unexpected cod comparison")
    context["Cod comparison"] = " • ".join(f"{r[0]} — {r[1]}" for r in (trout, murray))
    for category, count in (("Recreational species", 3), ("Pest Species", 2)):
        markup, = re.findall(TABLE, blocks[category], re.S)
        rows.extend(table(markup, LIMITS, count, category))
    if murray[0] not in [r["species"] for r in rows if r["category"] == "Recreational species"]:
        raise ValueError("Missing Murray cod row")
    descriptions = {name: description for name, _, description in (trout, murray)}
    for row in rows:
        label = row["species"].rstrip("*")
        if label in descriptions and "error" not in row:
            row["cod_comparison"] = descriptions[label]
    rows.append(dict(species="Yabby", category="Yabbies"))
    if len({r["species"] for r in rows}) != len(rows):
        raise ValueError("Duplicate species")
    return day.isoformat(), rows, context, map_url


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8", "replace")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("species", nargs="?", help="species or group text, omit for all")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.species) if args.species is not None else ""
        if args.species is not None and not term:
            raise Invalid("Enter a species label or omit the filter")
        page = fetch_text(URL)
        stamp, rows, rules, map_url = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
        matches = [r for r in rows if any(term in plain(label)
                   for label in (r["species"], r["category"], *r.get("aliases", [])))]
        warnings = [r["error"] for r in rows if "error" in r]
        matches = [r for r in matches if "error" not in r]
        if warnings and not matches:
            raise ValueError(f"{len(warnings)} skipped. " + " ".join(warnings))
        if not matches:
            raise Invalid("No matching guide label. Restrictions unknown.")
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        message = ("Network error" if code in (4, 5) else "Limits unknown") + f": {exc}"
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER, licence=LICENCE),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    meta = provenance(URL, OWNER, licence=LICENCE)
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, latest_data=stamp,
                timezone="Australia/Sydney", warning=NOTE, rules=rules, map_url=map_url)
    if (datetime.now(ZoneInfo("Australia/Sydney")).date() - datetime.fromisoformat(stamp).date()).days > 365:
        meta["warning"] += " Page over a year old. May be stale."
    if args.json:
        data = result_envelope(matches, meta)
        if warnings:
            meta.update(partial=True, skipped=len(warnings))
            data["warnings"] = warnings
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(f"{OWNER} | {URL} retrieved {meta['retrieved_at']} | {LICENCE}")
        print(f"Updated {stamp} | {len(matches)} of {len(rows)} entries | ACT dates (AEST/AEDT)")
        print(meta["warning"])
        if warnings:
            print("Skipped entries", len(warnings))
        for warning in warnings:
            print(warning)
        print("Species | Category | Size | Limit per day | Fishing season")
        for r in matches:
            print(r["species"], r["category"], r.get("size", "see rules"),
                  r.get("daily_limit", "see rules"), r.get("fishing_season", "see rules"), sep=" | ")
            if r.get("aliases"):
                print("Other labels", ", ".join(r["aliases"]))
            if "description" in r:
                print("Description", r["description"])
            if "cod_comparison" in r:
                print("Cod comparison", r["cod_comparison"])
        for key, value in rules.items():
            print(key, value, sep=" | ")
        print("Map", map_url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
