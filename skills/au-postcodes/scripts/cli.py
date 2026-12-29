#!/usr/bin/env python3
"""Look up postcode records in Matthew Proctor's Australian community directory."""
import argparse
import csv
import html
import io
import json
import re
import sys
from urllib.parse import parse_qsl, unquote, urlsplit
import unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Matthew Proctor"
SITE = "https://www.matthewproctor.com"
PAGE = SITE + "/australian_postcodes"
URL = SITE + "/Content/postcodes/australian_postcodes.csv"
RIGHTS = "Creative Commons Zero (CC0 1.0 Universal)"
STATES = ("ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA")
NOTICE = ("Community snapshot only. Currency unknown. Individual entries may be old or incomplete. "
          "Postcode types are no longer maintained. Does not verify Australia Post delivery or address validity.")


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, sorted(parse_qsl(parts.query, keep_blank_values=True))


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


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


def search_key(value):
    name = re.sub(r"\.(?=\s|$)", "", plain(value))
    return " ".join(name.replace("/", " ").split())


def download_url(page):
    links = set(re.findall(r'href="(Content/postcodes/australian_postcodes\.csv(?:\?v=[0-9]+)?)"', page))
    if len(links) != 1:
        raise ValueError("Missing or ambiguous postcode download")
    return SITE + "/" + links.pop()


def visible_directory(page):
    return re.sub(r"<!--.*?-->|<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)


def directory(source, today):
    page = visible_directory(source)
    if re.search(r"""<(?:a|link)\b[^>]*?(?:\srel\s*=\s*['"]?(?:[\w-]+\s+)*next\b|[?&](?:amp;)?(?:page|offset|start)=\d)""",
                 page, re.I):
        raise ValueError("Unexpected pagination in postcode directory")
    if re.search(r"\b(?:service unavailable|under maintenance|unable to load|failed to load|server error)\b", page, re.I):
        raise ValueError("Directory unavailable")
    # The visible dataset update can be months newer than the page's JSON-LD.
    labels = re.findall(r"Last Updated:</b>\s*([^<(]+)", page, re.I)
    if labels or "last updated:" in page.lower():
        if len(labels) != 1:
            raise ValueError("Missing or repeated directory update")
        label = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", labels[0].strip())
        stamp = datetime.strptime(label, "%B %d %Y").date()
    else:
        modified, = re.findall(r'"dateModified"\s*:\s*"([^"]+)"', source)
        stamp = date.fromisoformat(modified)
    totals = re.findall(r"database currently contains <b>([0-9,]+)</b> entries", page)
    states = re.findall(r"<td>([A-Z]{2,3})</td>\s*<td>[^<]+</td>\s*<td>([0-9,]+)</td>", page)
    if (len(totals) != 1 or len(states) != len(STATES) or "</html>" not in page):
        raise ValueError("Missing or changed directory metadata")
    counts = {state: int(count.replace(",", "")) for state, count in states}
    if (set(counts) != set(STATES)
            or sum(counts.values()) != int(totals[0].replace(",", ""))):
        raise ValueError("Directory state totals disagree")
    if today - stamp < timedelta(days=-1):
        raise ValueError("Directory update date in future")
    return stamp, counts


def records(reader, text, count):
    # Count logical records, even when blank lines or quoted newlines
    # happen to make the physical line count match the published total.
    last_line = reader.line_num
    try:
        for item in reader:
            last_line = reader.line_num
            yield item
        return
    except csv.Error:
        lines = text.splitlines()
        if len(lines) != count + 1 or "" in lines:
            raise
    # Recover only the unread suffix after a quoting error.
    for line in lines[last_line:]:
        try:
            yield next(csv.DictReader([line], fieldnames=reader.fieldnames, strict=True), {})
        except csv.Error:
            yield {}


def parse(text, counts, postcode, locality, state):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    fields = reader.fieldnames or []
    if (len(set(fields)) != len(fields) or any("\ufffd" in f for f in fields)
            or not {"id", "postcode", "locality", "state", "type", "status"} <= set(fields)):
        raise ValueError("Postcode CSV header or encoding changed")
    seen, totals, rows = set(), Counter(), []
    excluded = 0
    skipped = []
    size = 0
    for size, item in enumerate(records(reader, text, sum(counts.values())), 1):
        if not item:
            skipped.append(size + 1)
            continue
        if item["state"] in STATES:
            totals[item["state"]] += 1
        if None in item or any(v is None or "\ufffd" in v for v in item.values()):
            skipped.append(size + 1)
            continue
        key, code, name = item["id"], item["postcode"], item["locality"].strip()
        region, kind, note = item["state"], item["type"], item["status"]
        if (key in seen or not key.isdecimal() or not re.fullmatch("[0-9]{4}", code)
                or not name or not name.isprintable() or region not in STATES
                or kind not in ("", "Delivery Area", "LVR", "Post Office Boxes")):
            skipped.append(size + 1)
            continue
        seen.add(key)
        if re.match(r"Removed\b", note.strip(), re.I):
            excluded += 1
            continue
        if state and region != state or postcode and code != postcode or locality and search_key(name) != locality:
            continue
        rows.append(dict(record_id=key, postcode=code, locality=name, state=region,
                         postcode_type=kind or None, record_note=note or None,
                         local_government_area=item.get("lgaregion", "").strip() or None))
    if size != sum(counts.values()) or totals - Counter(counts):
        raise ValueError("CSV incomplete or different from directory totals")
    if size and size == len(skipped):
        raise ValueError("No readable postcodes")
    return rows, excluded, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    query = parser.add_mutually_exclusive_group(required=True)
    query.add_argument("--postcode", help="four digits, preserving leading zeros")
    query.add_argument("--locality", help="exact suburb or locality name, ignoring case")
    parser.add_argument("--state", choices=STATES, type=str.upper, help="state or territory abbreviation")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    licence = None
    try:
        args = parser.parse_args(argv)
        if args.postcode is not None and not re.fullmatch("[0-9]{4}", args.postcode):
            raise InputError("Supply all four postcode digits")
        name = search_key(args.locality) if args.locality is not None else None
        if name == "":
            raise InputError("Supply a locality")
        options = dict(allowed_hosts={"www.matthewproctor.com"}, timeout=20)
        source = fetch_text(PAGE, max_bytes=500_000, **options)
        page = visible_directory(source)
        if re.search(r"This dataset is made available via\s*(?:<[^>]+>\s*)*" + re.escape(RIGHTS), page):
            licence = RIGHTS
        today = datetime.now(timezone.utc).date()
        stamp, counts = directory(source, today)
        url = download_url(page)
        text = fetch_text(url, max_bytes=12_000_000, **options)
        rows, excluded, skipped = parse(text, counts, args.postcode, name, args.state)
        warning = " Directory is over 366 days old." if (today - stamp).days > 366 else ""
        if skipped:
            warning += f" Partial directory. Skipped {len(skipped)} CSV rows: " + ", ".join(map(str, skipped))
        if not sum(counts.values()):
            warning += " No postcodes listed. Postcodes unknown."
        elif not rows and skipped:
            raise ValueError("No verified match." + warning)
        elif not rows:
            raise InputError("No matching readable entry after excluding removed rows. Postcode unknown." + warning)
        meta = provenance(url, OWNER, licence=licence, latest_data=stamp.isoformat())
        meta.update(directory_url=PAGE, directory_rows=sum(counts.values()), removed_rows=excluded,
                    total=len(rows), returned=len(rows), paging_complete=True, notice=NOTICE + warning,
                    partial=bool(skipped), skipped_count=len(skipped), skipped_rows=skipped)
        return result_envelope(rows, meta)
    except (ValueError, csv.Error, nzfetch.FetchError) as exc:
        code, message = 6, f"Unexpected directory data: {exc}"
        if isinstance(exc, InputError):
            code, message = 2, str(exc)
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
            message = f"network error: {exc}"
        return error_envelope(code, message, provenance(PAGE, OWNER, licence=licence),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    payload = lookup(argv)
    if "--json" in argv:
        print(json.dumps(payload, ensure_ascii=False))
    elif "error" in payload:
        print(payload["error"]["message"], file=sys.stderr)
    else:
        meta = payload["meta"]
        print(f"{OWNER} | {meta['source_url']} | directory dated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        if meta.get("licence"):
            print(meta["licence"])
        print(f"{meta['total']} matching records. {meta['notice']}")
        for row in payload["results"]:
            print(row["postcode"], row["locality"], row["state"], row["postcode_type"] or "type unknown",
                  row["record_note"] or "no update note", "LGA " + (row["local_government_area"] or "unknown"),
                  sep=" | ")
    return payload.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
