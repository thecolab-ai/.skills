#!/usr/bin/env python3
"""Read public cemetery visiting hours only, including vehicle gate restrictions."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

SOURCES = {
    "palmerston-north": ("Palmerston North City Council", "https://www.pncc.govt.nz/Services/Cemeteries-and-cremation",
                        "Cemeteries and cremation", "Kelvin Grove, Terrace End and Ashhurst"),
    "upper-hutt": ("Upper Hutt City Council", "https://www.upperhutt.govt.nz/services/akatarawa-cemetery/visit-cemetery",
                   "Visit Akatārawa Cemetery", "Akatārawa Cemetery"),
    "tauranga": ("Tauranga City Council", "https://www.tauranga.govt.nz/services/cemeteries",
                 "Cemeteries", "Pyes Pā Memorial Park"),
    "waipa": ("Waipā District Council", "https://www.waipadc.govt.nz/our-services/cemeteries",
              "Cemeteries", "Waipā District Council cemeteries"),
}
NOTE = ("Published visiting rules only. Undated. Current access, exceptions and unscheduled closures unknown. "
        "Keep seasonal rules and any separate vehicle limits together. No office or service hours.")
TIME = r"(?:1[0-2]|[1-9])(?:[:.][0-5]\d)?[ap]m"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(ok):
    if not ok:
        raise ValueError("Unexpected hours")


def text(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def council_name(value):
    key = plain(value)
    for council, sites in {
        "palmerston-north": ("kelvin grove", "terrace end", "ashhurst"),
        "upper-hutt": ("akatarawa",),
        "tauranga": ("pyes pa", "pyes pa memorial park"),
        "waipa": ("te awamutu", "hautapu", "leamington"),
    }.items():
        if key.removesuffix(" cemetery") in sites:
            return council
    return key.replace(" ", "-")


def parse(page, council, skipped=None):
    _, _, title, place = SOURCES[council]
    require(page.count("</html>") == 1 and "\ufffd" not in page)
    require(not re.search(r"""rel\s*=\s*["']?next\b|[?&]page=|load more""", page, re.I))
    body = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", "", page, flags=re.S | re.I)
    body = body[body.rfind("<h1"):]
    require(text(body.split("</h1>", 1)[0]) == title)
    content = text(body)
    require(not re.search(r"temporar(?:y|ily) clos|holiday hours|extended hours|restricted access|gates? locked early",
                          content, re.I))
    lines = [text(x) for _, x in re.findall(r"<(h[1-4]|p|li)\b[^>]*>(.*?)</\1>", body, re.S) if text(x)]

    def block(start, count):
        i, = [i for i, line in enumerate(lines) if line.startswith(start)]
        values = lines[i:i+count]
        require(len(values) == count and " ".join(values) in content)
        return values

    if council == "palmerston-north":
        head, summer, rest, after = block(place + " cemeteries", 4)
        require(head == place + " cemeteries are open to visit seven days a week.")
        require(re.fullmatch(fr"{TIME} to {TIME} in summer \(daylight saving hours\)", summer))
        require(re.fullmatch(fr"{TIME} to {TIME} the rest of the year", rest))
        require(after.startswith("If you have any queries"))
        return [dict(site=place, access="visiting", rules=[head, summer, rest])]
    if council == "upper-hutt":
        _, normal, dst, after = block("Opening hours", 4)
        require(re.fullmatch(fr"Gates open daily from {TIME} to {TIME}\.", normal))
        require(re.fullmatch(fr"During daylight saving seasons, gates close at {TIME}\.", dst))
        require(after == "Service hours")
        return [dict(site=place, access="gates", rules=[normal, dst])]
    if council == "tauranga":
        row, after = block(place + " on ", 2)
        require(after.startswith("Presbyterian Cemetery on "))
        hours = row.split(", ", 1)[1]
        require(re.fullmatch(fr"open daily from {TIME} - {TIME} \(summer\), {TIME} \(winter\)", hours))
        return [dict(site=place, access="visiting", rules=[hours])]
    intro, vehicles, winter, summer, after = block("Waipā District Council operates", 5)
    require(after.startswith("If you would like more information"))
    rows = []
    if skipped is None:
        skipped = []
    visits = ("All cemeteries are open for visiting 24 hours a day, all year round. "
              "Please be mindful of the times gates are locked to vehicles at night.")
    if intro.partition(". ")[2] == visits:
        rows.append(dict(site=place, access="visiting", rules=[visits]))
    else:
        skipped.append("Waipā general visiting hours")
    sites = "Te Awamutu, Hautapu and Leamington"
    if (vehicles == sites + " cemeteries have automatic gates that operate at the following times:"
            and re.fullmatch(fr"Winter: {TIME} [–-] {TIME}", winter)
            and re.fullmatch(fr"Summer \(daylight savings\): {TIME} [–-] {TIME} \(from the last Sunday in September "
                             r"to the first Sunday in April\)", summer)):
        rows.append(dict(site=sites, access="vehicle gates", rules=[vehicles, winter, summer]))
    else:
        skipped.append(sites + " vehicle gates")
    require(rows)
    return rows


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("council", choices=SOURCES, type=council_name,
                        help="council or a covered cemetery name")
    parser.add_argument("--json", action="store_true")
    owner, url, *_ = SOURCES["palmerston-north"]
    try:
        council = parser.parse_args(argv).council
        owner, url, *_ = SOURCES[council]
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={urlsplit(url).hostname}, timeout=15, max_bytes=500_000)
        if final.partition("#")[0].removesuffix("/") != url:
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        skipped = []
        rows = parse(page, council, skipped)
        note = NOTE
        if skipped:
            note = f"Skipped {len(skipped)} unverifiable schedule ({skipped[0]}). " + (
                "Vehicle access unknown. " if rows[0]["access"] == "visiting" else "Visiting hours unknown. ") + NOTE
        rights = "Check Creative Commons terms" if council == "palmerston-north" else "Personal non-commercial use"
        meta = provenance(url, owner, licence=f"© {owner}. {rights}.")
        meta.update(total=len(rows), latest_data=None, paging_complete=True, partial=True,
                    time_zone="Pacific/Auckland", note=note, skipped=skipped, skipped_count=len(skipped))
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, owner))
    except nzfetch.FetchError as exc:
        if council == "waipa" and exc.status == 405:
            return error_envelope(4, "Waipā refused access from this network (HTTP 405). Hours unknown.",
                                  provenance(url, owner), retry_after=exc.retry_after)
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, owner), retry_after=exc.retry_after)
    except (ValueError, IndexError):
        return error_envelope(6, "Missing or changed council visiting hours. Access unknown.", provenance(url, owner))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(meta["licence"], meta["time_zone"], "| Schedules:", meta["total"])
        print(meta["note"])
        for row in data["results"]:
            print(row["site"] if not row["rules"][0].startswith(row["site"]) else row["access"], "|", *row["rules"])
        print(meta["source_url"], "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
