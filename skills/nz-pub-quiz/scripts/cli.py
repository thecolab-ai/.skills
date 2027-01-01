#!/usr/bin/env python3
"""Read New Zealand quiz nights listed by Believe It Or Not."""
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

INDEX = "https://www.believeitornot.co.nz/findaquiz.html"
OWNER = "Believe It Or Not (Sky Network Television)"
NOTE = ("Indicative recurring schedules only. Listing update dates, completeness, holiday changes "
        "and operation on specific dates unknown. Check the full frequency text.")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
REGION = re.compile(
    r'data-target="#([a-z]+)"[^>]*>\s*([^<]+)</a>\s*<ul class="collapse" id="([a-z]+)">\s*'
    r'<script>\s*appendItems\("(https://static\.sky\.co\.nz/bion/(?:North|South)_Island_[a-zA-Z_]+\.csv\.json)",'
    r'\s*"([a-z]+)"\)\s*;?\s*</script>\s*</ul>')


def fetch_bytes(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if final != url:
        raise ValueError("Redirect changed the requested resource")
    return body


def fetch_text(url, **options):
    body = fetch_bytes(url, expect_json=False, **options)
    return body.decode("utf-8")


def fetch_json(url, **options):
    body = fetch_bytes(url, expect_json=True, accept="application/json,*/*", **options)
    return json.loads(body.decode("utf-8"))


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


def weekday(value):
    value = value.strip().title()
    return next((day for day in DAYS if day[:3] == value), value)


def region_parts(value):
    return ["wanganui" if part == "whanganui" else part for part in map(plain, value.split("/"))]


def search_key(value):
    # Some files print a question mark in place of a possessive apostrophe.
    # Never treat it as a wildcard or guess at damaged place names.
    text = re.sub(r"(?<=\w)\?(?=s\b)", "", value)
    return re.sub(r"\bwhanganui\b", "wanganui", text)


def matches_text(row, term):
    key = search_key(term)
    for field in ("venue", "suburb", "address"):
        text = plain(row[field])
        if term in text or key in search_key(text):
            return True
    return False


def label(value):
    if not isinstance(value, str):
        raise ValueError("Missing or invalid directory field")
    value = " ".join(html.unescape(value).split())
    if (not value.strip("\u200b\ufeff ") or "\ufffd" in value or "<" in value
            or re.search(r"[\x00-\x1f\ud800-\udfff]", value)):
        raise ValueError("Missing or invalid directory field")
    return value


def regions(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    blocks = REGION.findall(page)
    if ("</html>" not in page or "Pub Quizzes Near You" not in page or not blocks
            or len(blocks) != page.count('appendItems("') or len(blocks) != page.count('<ul class="collapse"')
            or re.search(r"""\srel\s*=\s*(?:"[^"]*\bnext\b|'[^']*\bnext\b|next\b)""", page, re.I)):
        raise ValueError("Incomplete or changed quiz directory")
    rows = []
    for target, name, section, url, key in blocks:
        if target != section or section != key:
            raise ValueError("Region and file target disagree")
        rows.append(dict(region=label(name), url=url))
    if any(len({r[k] for r in rows}) != len(rows) for k in ("region", "url")):
        raise ValueError("Repeated region or file")
    return rows


def listing(record):
    if not isinstance(record, dict) or set(record) != {"Name", "Suburb", "Address", "Datetime"}:
        raise ValueError("Changed listing fields")
    schedule = label(record["Datetime"])
    days = [d for d in DAYS if re.search(rf"\b{d}s?\b", schedule, re.I)]
    # Validate each whole clock value. The minutes in 17:05pm alone look like 05pm.
    times = re.findall(r"\b\d+(?:[.:]\d+)*\s*[ap]m\b", schedule, re.I)
    if not days or not times or not all(
            re.fullmatch(r"(?:0?[1-9]|1[012])(?:[.:][0-5]\d)?\s*[ap]m", t, re.I) for t in times):
        raise ValueError("Unrecognised day or time in schedule")
    return dict(venue=label(record["Name"]), suburb=label(record["Suburb"]),
                address=label(record["Address"]), schedule=schedule, days=days)


def record_name(record):
    if isinstance(record, dict):
        for field in ("Name", "Suburb", "Address"):
            try:
                return label(record.get(field))
            except ValueError:
                continue
    return "unknown venue"


def listings(records, region, skipped):
    if not isinstance(records, list):
        raise ValueError("Unexpected regional file")
    rows = []
    for pos, record in enumerate(records, 1):
        try:
            rows.append(listing(record))
        except ValueError as exc:
            skipped.append(f"{region} row {pos} ({record_name(record)}): {exc}")
    return rows


def skip_notice(skipped):
    if not skipped:
        return ""
    noun = "listing" if len(skipped) == 1 else "listings"
    return f" Skipped {len(skipped)} {noun}. " + " | ".join(skipped)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--regions", action="store_true", help="List published regions")
    group.add_argument("--region", help="Exact region or one part of a slash-separated name")
    parser.add_argument("--day", choices=DAYS, type=weekday, help="Weekday or three-letter abbreviation")
    parser.add_argument("--search", help="Text in venue, address or suburb")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    skipped = []
    try:
        args = parser.parse_args(argv)
        if args.regions and (args.search is not None or args.day):
            raise Invalid("Choose a region before filtering")
        if any(value is not None and not plain(value.strip()) for value in (args.region, args.search)):
            raise Invalid("Supply nonblank filters")
        directory = regions(fetch_text(url, allowed_hosts=["www.believeitornot.co.nz"],
                                       timeout=12, max_bytes=250000))
        selected = None
        unverified, empty = [], []
        if args.regions:
            listed = rows = directory
        else:
            region = region_parts(args.region)
            matches = []
            for entry in directory:
                parts = region_parts(entry["region"])
                if region == parts or (len(region) == 1 and region[0] in parts):
                    matches.append(entry)
            if not matches:
                raise Invalid("Unknown region. See --regions.")
            selected = " / ".join(r["region"] for r in matches)
            listed = []
            for match in matches:
                url = match["url"]
                try:
                    records = fetch_json(url, allowed_hosts=["static.sky.co.nz"], timeout=12, max_bytes=500000)
                    entries = listings(records, match["region"], skipped)
                    if not records:
                        empty.append(match["region"])
                except (ValueError, nzfetch.FetchError) as exc:
                    if (len(matches) == 1 or isinstance(exc, nzfetch.Blocked)
                            or (isinstance(exc, nzfetch.FetchError) and exc.limited)):
                        raise
                    unverified.append(match["region"])
                    if len(unverified) == len(matches):
                        raise
                    continue
                if len(matches) > 1:
                    for entry in entries:
                        entry["region"] = match["region"]
                listed.extend(entries)
            if len(matches) > 1:
                url = INDEX
            term = plain(args.search)
            rows = [r for r in listed if (not args.day or args.day in r["days"])
                    and (not term or matches_text(r, term))]
            if not rows:
                if unverified or skipped:
                    raise ValueError("No verified match in incomplete regional files")
                if listed:
                    raise Invalid("No matching quiz listing. Service unknown.")
        meta = provenance(url, OWNER)
        meta.update(directory=INDEX, region=selected, listed=len(listed) + len(skipped), returned=len(rows),
                    skipped_count=len(skipped), skipped=skipped,
                    paging_complete=True, partial=True, latest_data=None, warning=NOTE + skip_notice(skipped),
                    time_zone="NZ local venue time (Pacific/Auckland)")
        if not args.regions and any("?" in r[k] for r in rows for k in ("venue", "suburb", "address")):
            meta["warning"] += " The source prints '?' in some names or addresses. Spelling is uncertain."
        if empty:
            meta["warning"] += f" No quizzes listed for {', '.join(empty)}. Service unknown."
        if unverified:
            meta["warning"] += f" Unverified files for {', '.join(unverified)}. Counts exclude these regions."
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify quiz directory: {exc}"
        meta = provenance(url, OWNER)
        if skipped:
            meta.update(skipped_count=len(skipped), skipped=skipped)
        result = error_envelope(code, msg + skip_notice(skipped), meta, retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | Pacific/Auckland")
        print(meta["warning"])
        for r in rows:
            if args.regions:
                print(r["region"], r["url"])
            else:
                print(r.get("region", selected), r["venue"], r["suburb"], r["address"], r["schedule"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
