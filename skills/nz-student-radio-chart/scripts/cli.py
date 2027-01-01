#!/usr/bin/env python3
"""Read the Student Radio Network's published Top 10 or station Hit Picks."""
import unicodedata
import html
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

URL = "https://s3.ap-southeast-2.amazonaws.com/srn.nz/srn-top10.json"
OWNER = "Student Radio Network"
STATIONS = {"radioActive": "Radio Active", "radioControl": "Radio Control",
            "radioOne": "Radio One", "ninetyFiveB": "95bFM", "rdu": "RDU"}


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


def field(item, key):
    value = item[key]
    if not isinstance(value, str) or not value.strip() or re.search(r"[\ud800-\udfff\ufffd]", value):
        raise ValueError(f"Invalid {key}")
    return value.strip()


def track(item):
    return dict(artist=field(item, "artist"), track=field(item, "track"))


def paginated(payload):
    for key, value in payload.items():
        name = key.replace("_", "").casefold()
        if name in {"page", "totalpages"} and value not in (None, 1, "1"):
            return True
        if name in {"next", "pagination", "nextpage", "nextpagetoken", "hasmore"} and value:
            return True
        if name == "links" and isinstance(value, dict) and value.get("next"):
            return True
    return False


def parse(payload, today, listing):
    label = field(payload, "weekEnding")
    match = re.fullmatch(r"Week (\d{1,2}) ending Sunday ([A-Za-z]+) (\d{1,2})(?:st|nd|rd|th)? (\d{4})", label)
    if not match or not 1 <= int(match[1]) <= 53:
        raise ValueError("Unrecognised SRN week")
    ending = datetime.strptime(" ".join(match.groups()[1:]), "%B %d %Y").date()
    if ending.weekday() != 6 or (ending - today).days > 6:
        raise ValueError("Unexpected chart week ending date")
    submitted = field(payload, "submitted")
    sent = datetime.strptime(submitted, "%A, %B %d, %Y %I:%M %p").date()
    if (submitted.split(",")[0].casefold() != sent.strftime("%A").casefold()
            or sent > today or abs((ending - sent).days) > 7):
        raise ValueError("Inconsistent submission date")
    chart, picks = payload["top10"], payload["hitPicks"]
    if paginated(payload):
        raise ValueError("Unexpected paginated chart")
    if (not isinstance(chart, list) or len(chart) not in (9, 10)
            or not isinstance(picks, dict) or not picks or set(picks) - set(STATIONS)):
        raise ValueError("Missing or unexpected tracks or stations")

    rows, skipped = [], []
    if listing == "picks":
        for key, name in STATIONS.items():
            try:
                rows.append(dict(station=name, **track(picks[key])))
            except (KeyError, TypeError, ValueError):
                skipped.append(name)
    else:
        # Only bridge a missing slot when the explicit ranks locate it uniquely.
        ranks = [r.get("rank") if isinstance(r, dict) else None for r in chart]
        if len(chart) == 9:
            if any(type(n) is not int or not 1 <= n <= 10 for n in ranks) or ranks != sorted(set(ranks)):
                raise ValueError("Cannot locate missing rank")
            missing, = set(range(1, 11)) - set(ranks)
            chart = chart[:missing - 1] + [None] + chart[missing - 1:]
        elif ranks.count(ranks[0]) == len(ranks):
            raise ValueError("Cannot verify repeated rank")
        seen = set()
        for rank, record in enumerate(chart, 1):
            try:
                if type(record["rank"]) is not int or record["rank"] != rank:
                    raise ValueError("Unexpected rank")
                song = track(record)
                pair = song["artist"], song["track"]
                if pair in seen:
                    raise ValueError("Duplicate chart entry")
                seen.add(pair)
                rows.append(dict(rank=rank, **song))
            except (KeyError, TypeError, ValueError):
                skipped.append(f"rank {rank}")
    return label, ending, submitted, rows, skipped


def matches_query(row, term):
    for key in ("artist", "track", "station"):
        if key not in row:
            continue
        value = plain(row[key])
        if term in value or term.replace(" and ", " & ") in value.replace(" and ", " & "):
            return True
        if key == "station" and term.replace(" ", "") == value.replace(" ", ""):
            return True
    return False


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("list", choices=("top10", "picks"))
    parser.add_argument("--query", help="Part of an artist, track or station name")
    parser.add_argument("--json", action="store_true")
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.query is not None and not plain(args.query):
            raise Invalid("Enter an artist, track or station name")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"s3.ap-southeast-2.amazonaws.com"},
                                            timeout=12, max_bytes=64000,
                                            accept="application/json,*/*", expect_json=True)
        if final.partition("#")[0] != URL:
            raise ValueError("Unexpected redirect from the requested feed")
        payload = json.loads(raw.decode("utf-8"))
        today = nztime.now().date()
        label, ending, submitted, rows, skipped = parse(payload, today, args.list)
        term = plain(args.query)
        matches = [r for r in rows if matches_query(r, term)]
        omissions = f"Skipped {len(skipped)} unreadable entries: {', '.join(skipped)}. " if skipped else ""
        if not matches and skipped:
            raise ValueError(omissions + f"Cannot verify matches for {label}")
        if not matches:
            raise Invalid(f"No match in {args.list} for {label}")
        stale = (today - ending).days >= 7
        note = ("Older chart. The week ended at least seven days ago. " if stale else "")
        note += omissions + "Published SRN week only. Current rankings unknown. Station Hit Picks are unranked."
        meta = provenance(URL, OWNER, licence="No open licence identified", latest_data=ending.isoformat())
        meta.update(week_label=label, submitted_label=submitted, as_of_nz=today.isoformat(), stale=stale,
                    listing=args.list, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, warning=note)
        return result_envelope(matches, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Cannot verify SRN chart: {exc}"
    return error_envelope(code, message, provenance(URL, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", meta["retrieved_at"])
        print("{week_label} | {listing} | {returned} of {total} | NZ date {as_of_nz}".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print(row.get("station", row.get("rank")), row["artist"], row["track"], sep=" — ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
