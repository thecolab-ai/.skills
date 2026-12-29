#!/usr/bin/env python3
"""Read the latest Australian federal parliamentary sitting calendar."""
import argparse
import html
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch  # noqa: E402

INDEX = "https://www.aph.gov.au/About_Parliament/Sitting_Calendar"
ZONE = "Australia/Sydney"
OWNER = "Parliament of Australia"
LICENCE = "CC BY-NC-ND 4.0 with exceptions"
HOSTS = {"www.aph.gov.au", "static.aph.gov.au"}


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=HOSTS, max_bytes=1_000_000, timeout=15)
    requested, actual = urlsplit(url), urlsplit(final)
    paths = {requested.path.removesuffix("/")}
    if url == INDEX:
        # The sitting calendar redirects to the events view with filters in a fragment.
        paths.add("/News_and_Events/Events_Calendar/Events_Search_Result")
    if (actual.scheme != requested.scheme or actual.netloc != requested.netloc
            or actual.path.removesuffix("/") not in paths
            or sorted(parse_qsl(actual.query, keep_blank_values=True)) !=
            sorted(parse_qsl(requested.query, keep_blank_values=True))):
        raise ValueError("Unexpected redirect away from the requested calendar")
    return body.decode("utf-8-sig")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def discover(page, year):
    if "WAF Block Page" in page:
        raise nzfetch.Blocked("Parliament blocked access to its calendar")
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    links = re.findall(r'href="(https://static\.aph\.gov\.au/[^"]+\.ics(?:\?[^"]*)?)">'
                       r'\s*(\d{4}) Sitting Calendar\s*</a>', page, re.I)
    if not links or "</html>" not in page or re.search(
            r"""\bhref\s*=\s*["']?[^"'<>#\s]*(?:\?|&(?:amp;)?)page=\d+|"""
            r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])""", page, re.I):
        raise ValueError("Missing or incomplete calendar page")
    latest = max(int(y) for _, y in links)
    urls = {html.unescape(url) for url, y in links if int(y) == latest}
    if len(urls) != 1 or latest > year + 1:
        raise ValueError("Ambiguous or unexpected calendar year")
    return urls.pop(), latest


def unescape(value):
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m[1].lower() == "n" else m[1], value)


def event(block, year):
    fields = {}
    for line in block.strip().splitlines():
        key, sep, value = line.partition(":")
        key = key.upper()
        name = key.partition(";")[0]
        if not sep or key in fields or name in ("RRULE", "RDATE", "EXDATE", "RECURRENCE-ID", "STATUS"):
            raise ValueError("Unsupported or repeated event field")
        fields[key] = value.strip()
    for field in ("DTSTART;VALUE=DATE", "DTEND;VALUE=DATE"):
        if not re.fullmatch(r"[0-9]{8}", fields[field]):
            raise ValueError(f"Expected eight digits for {field}")
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", fields["DTSTAMP"]):
        raise ValueError("Expected fixed-width UTC DTSTAMP")
    start = datetime.strptime(fields["DTSTART;VALUE=DATE"], "%Y%m%d").date()
    end = datetime.strptime(fields["DTEND;VALUE=DATE"], "%Y%m%d").date() - timedelta(days=1)
    stamp = datetime.strptime(fields["DTSTAMP"], "%Y%m%dT%H%M%SZ")
    if (start.year != year or end.year != year or end < start or not fields["SUMMARY"]
            or not fields["UID"]):
        raise ValueError("Invalid calendar dates, title or identifier")
    return dict(uid=fields["UID"], start=start.isoformat(), end_inclusive=end.isoformat(),
                summary=unescape(fields["SUMMARY"]), description=unescape(fields.get("DESCRIPTION", "")) or None,
                location=unescape(fields.get("LOCATION", "")) or None, dtstamp=stamp.isoformat() + "Z")


def sitting_chamber(summary, description):
    title = plain(summary)
    if re.fullmatch(r"parliament sitting both houses(?: \((?:budget|centenary sittings)\))?", title):
        return "both"
    if match := re.fullmatch(r"(house|senate) sitting only(?:, (?:additional|(?:supplementary )?budget) estimates)?", title):
        return match[1]
    if re.search(r"\bsittings?\b", title + " " + plain(description)):
        raise ValueError(f"Unrecognised sitting label: {summary}")
    return None


def parse(source, year, chamber=None):
    source = re.sub(r"\r?\n[ \t]", "", source.strip()).replace("\r\n", "\n")
    event_pattern = re.compile(r"^BEGIN:VEVENT\n(.*?)^END:VEVENT$", re.S | re.M)
    blocks = event_pattern.findall(source)
    header = event_pattern.sub("", source)
    versions = [line for line in header.splitlines() if line.upper().startswith("VERSION:")]
    methods = [line.upper() for line in header.splitlines() if line.upper().startswith("METHOD:")]
    if methods and methods != ["METHOD:PUBLISH"]:
        raise ValueError("Expected a published calendar")
    if (versions != ["VERSION:2.0"]
            or re.search(r"^(?:UID|SUMMARY|DTSTAMP|DTSTART|DTEND|STATUS|RRULE|RDATE|EXDATE)[:;]", header, re.I | re.M)):
        raise ValueError("Invalid calendar version or event fields outside a VEVENT")
    if (not source.startswith("BEGIN:VCALENDAR\n") or not source.endswith("\nEND:VCALENDAR")
            or f"X-WR-TIMEZONE:{ZONE}" not in header.splitlines() or source.count("BEGIN:VCALENDAR") != 1
            or source.count("BEGIN:VEVENT") != len(blocks) or source.count("END:VEVENT") != len(blocks)):
        raise ValueError("Incomplete or unexpected iCalendar file")
    events, skipped, seen = [], [], set()
    for pos, block in enumerate(blocks, 1):
        try:
            row = event(block, year)
            if row["uid"] in seen:
                raise ValueError("Duplicate event")
            seen.add(row["uid"])
            if chamber:
                row["sitting_chamber"] = sitting_chamber(row["summary"], row["description"])
            events.append(row)
        except (ValueError, KeyError, OverflowError) as exc:
            ident = re.search(r"^UID:(.+)$", block, re.M)
            skipped.append(dict(position=pos, uid=ident[1] if ident else None, reason=str(exc)))
    if not blocks:
        allowed = ("BEGIN:VCALENDAR", "END:VCALENDAR", "VERSION:", "PRODID:", "CALSCALE:", "METHOD:PUBLISH", "X-WR-")
        if any(line and not line.startswith(allowed) for line in header.splitlines()):
            raise ValueError("Unexpected content in empty calendar")
    else:
        # A damaged event can still supply the only sitting label in the file.
        titles = (title for block in blocks for title in re.findall(r"^SUMMARY:(.*)$", block, re.M | re.I))
        if not events or not any(re.search(r"\bsittings?\b", plain(title)) for title in titles):
            raise ValueError("Calendar contains no readable events or no sitting labels")
    return sorted(events, key=lambda x: x["start"]), skipped


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--date", help="Canberra calendar date YYYY-MM-DD")
    parser.add_argument("--search", help="substring of event summary or description")
    parser.add_argument("--chamber", type=plain, choices=("house", "senate", "both"),
                        help="scheduled sittings only, including dates when both houses sit")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.date is not None:
            try:
                if date.fromisoformat(args.date).isoformat() != args.date:
                    raise ValueError
            except ValueError:
                raise InvalidInput("Use a valid YYYY-MM-DD date") from None
        if args.search is not None and not plain(args.search):
            raise InvalidInput("Supply nonblank event text")
        today = datetime.now(ZoneInfo(ZONE)).date()
        page = fetch_text(INDEX)
        url, year = discover(page, today.year)
        if args.date and int(args.date[:4]) != year:
            raise InvalidInput(f"Latest published file covers {year} only")
        events, skipped = parse(fetch_text(url), year, args.chamber)
        query = plain(args.search)
        matches = [row for row in events
                   if (not args.date or row["start"] <= args.date <= row["end_inclusive"])
                   and (not args.chamber or row["sitting_chamber"] in (args.chamber, "both"))
                   and any(query in plain(row[k]) for k in ("summary", "description"))]
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=str(year))
        meta.update(index_url=INDEX, time_zone=ZONE, total_events=len(events) + len(skipped),
                    matches=len(matches), paging_complete=True, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if year < today.year:
            meta["warning"] = "Stale calendar. Only a past year is published."
        if skipped and not matches:
            return error_envelope(6, "No verifiable match in partial calendar", meta)
        if not events:
            meta["warning"] = "No events listed. Check Parliament for sitting dates. " + meta.get("warning", "")
        return result_envelope(matches, meta)
    except InvalidInput as exc:
        code, message = 2, str(exc)
    except ZoneInfoNotFoundError:
        code, message = 3, "Missing Canberra time zone data"
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, str(exc)
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(f"{OWNER} | {m['source_url']} | retrieved {m['retrieved_at']}")
        print(f"{m['matches']} matches of {m['total_events']} events in {m['latest_data']}, Canberra dates")
        if meta_warning := m.get("warning"):
            print(meta_warning)
        for skip in m["skipped"]:
            print("Partial calendar, skipped", skip)
        for row in data["results"]:
            print(row["start"], "through", row["end_inclusive"], "|", row["summary"])
            print(row["description"] or "", row["location"] or "", "DTSTAMP", row["dtstamp"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
