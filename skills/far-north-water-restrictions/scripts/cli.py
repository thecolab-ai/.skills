#!/usr/bin/env python3
"""Read Far North District Council's published water supply restriction levels."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.fndc.govt.nz/Services/Water/water-supply-restriction-levels"
OWNER = "Far North District Council"
TERMS = "https://www.fndc.govt.nz/Council/Performance-and-transparency/terms-and-conditions"
SUPPLIES = {"kaikohe-ngawha", "kaitaia", "kawakawa-moerewa", "kerikeri-waipapa",
            "paihia-opua-waitangi", "okaihau", "omanaia-rawene", "opononi-omapere"}


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def normalise(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold().strip())
                   if not unicodedata.combining(c))


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def parse(page, now):
    stamp, = re.findall(r'"dateModified"\s*:\s*"([^"]+)"', page)
    updated = datetime.fromisoformat(stamp)
    if updated.tzinfo is None or updated.utcoffset() != updated.astimezone(NZ).utcoffset():
        raise ValueError("Missing or unexpected NZ time offset")
    if updated > now + timedelta(minutes=5):
        raise ValueError("Future page update")
    printed, = re.findall(r'Last updated:\s*([^<]+)</p>', page)
    if datetime.strptime(printed.strip(), "%d %b %Y %I:%M%p") != updated.replace(tzinfo=None, second=0, microsecond=0):
        raise ValueError("Conflicting page update dates")
    section, = re.findall(r'<h1[^>]*>Water supply restriction levels</h1>(.*?)Additional information', page, re.S)
    paragraphs = [text(p) for p in re.findall(r'<p\b[^>]*>(.*?)</p>', section, re.S) if text(p)]
    if len(paragraphs) != 9 or "water restriction level" in paragraphs[0]:
        raise ValueError("Expected overview and eight water supply notices")
    overview = paragraphs[0]
    rows = []
    for line in paragraphs[1:]:
        match = re.fullmatch(r"(.+?) water restriction level Level ([1-4]) [-–] (.+)", line)
        if not match:
            raise ValueError("Unrecognised restriction notice")
        name, level, rule = match.groups()
        rows.append(dict(supply=name, level=int(level), rule=rule))
    if {normalise(r["supply"]) for r in rows} != SUPPLIES:
        raise ValueError("Incomplete or changed supply list")
    warnings = ["Page update time does not establish the effective date. Verify current notices with FNDC."]
    if re.search(r"no (?:water )?restrictions", overview, re.I) and any(r["level"] > 1 for r in rows):
        warnings.append("Conflicting source: the overview says no restrictions but individual supplies list higher levels.")
    if now - updated > timedelta(days=30):
        warnings.append("Page over 30 days old. Current restrictions unknown.")
    return rows, dict(latest_data=stamp, overview=overview, warnings=warnings)


def lookup(argv):
    parser = Parser(description=__doc__)
    parser.add_argument("--town", help="exact town or full supply name, ignoring accents and case")
    parser.add_argument("--json", action="store_true", help="machine-readable output")

    def meta():
        return provenance(URL, OWNER, licence=f"Copyright {OWNER}. {TERMS}")

    try:
        args = parser.parse_args(argv)
        town = normalise(args.town) if args.town is not None else None
        if town is not None and not any(town == s or town in s.split("-") for s in SUPPLIES):
            raise InputError("Use a town in one of these supplies: " + ", ".join(sorted(SUPPLIES)))
        page = nzfetch.fetch_text(URL, allowed_hosts={"www.fndc.govt.nz"}, timeout=18, max_bytes=2_000_000)
        rows, notes = parse(page, datetime.now(timezone.utc))
        selected = [r for r in rows if town is None or town == normalise(r["supply"])
                    or town in normalise(r["supply"]).split("-")]
        return result_envelope(selected, dict(meta(), **notes, supplies_checked=len(rows),
                                              total=len(selected), paging_complete=True))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Cannot verify council notices: {exc}", meta())


def main(argv):
    payload = lookup(argv)
    error = payload.get("error")
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        info = payload["meta"]
        print("{publisher} | updated {latest_data} | retrieved {retrieved_at}\n{source_url}".format(**info))
        print("{total} of {supplies_checked} supplies".format(**info))
        for row in payload["results"]:
            print("{supply} | Level {level} | {rule}".format(**row))
        print("Council overview:", info["overview"])
        for warning in info["warnings"]:
            print(warning)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
