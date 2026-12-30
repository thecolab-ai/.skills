#!/usr/bin/env python3
"""Read one Universities New Zealand national scholarship directory."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.universitiesnz.ac.nz"
BASE = f"https://{HOST}"
OWNER = "Universities New Zealand – Te Pōkai Tara"
PROGRAMME_PATHS = {("www.cambridgetrust.org", "/"),
                   ("milfordfoundation.co.nz", "/scholarship/"),
                   ("scholarships.harvard.edu", "/international-graduate-students/new-zealand/")}
NOTE = ("Directory only. Update date, current availability and application status unknown. "
        "No year assumed. Check the award page and regulations for applicable deadlines.")


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def read_source(url):
    body, _, final = nzfetch.fetch_bytes(
        url, timeout=14, allowed_hosts={HOST}, max_bytes=500_000, expect_json=False)
    requested, landed = urlsplit(url), urlsplit(final)
    if (landed.scheme != "https" or landed.netloc.lower() not in (requested.netloc, requested.netloc + ":443")
            or landed.path not in (requested.path, requested.path + "/")
            or landed.query):
        raise ValueError("Unexpected destination or changed request parameters")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def key(s):
    return "".join(c for c in plain(s) if c.isalnum())


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def details(heading, body, today):
    title = clean(heading)
    links = re.findall(r'<a [^>]*href="([^"]+)"', heading)
    url = urljoin(BASE, html.unescape(links[0])) if links else None
    if (len(links) > 1 or (url and not url.startswith(BASE + "/"))
            or heading.count("<a ") != len(links) or not key(title) or not clean(body)
            or "\ufffd" in html.unescape(heading + body)
            or re.search(r"<(?:del|s|strike)\b|line-through", heading + body, re.I)):
        raise ValueError("Invalid scholarship name, body or link")
    # Some unlinked headings have a public programme page in the body.
    # Only cite the information pages seen in the directory. Never follow them.
    information = None
    if not url:
        for href in re.findall(r'<a\b[^>]*\shref="([^"]+)"', body):
            try:
                link = urlsplit(href)
            except ValueError:
                continue
            if (link.scheme == "https" and not link.query and not link.fragment
                    and (link.netloc, link.path) in PROGRAMME_PATHS):
                information = href
                break
    lines = [clean(s) for s in re.split(r"<br\s*/?>|</(?:p|div)>", body)]
    timing = []
    schedule = []
    review = []
    dates = []
    warnings = []
    for line in lines:
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if re.search(r"\b(?:offered every|application rounds each year|applications next open|study commencing)\b",
                         sentence, re.I):
                timing.append(sentence)
        if "under review" in line.casefold() or "not being offered" in line.casefold():
            review.append(line)
        elif re.fullmatch(r"Round \d+", line):
            schedule.append(line)
        elif re.match(r"Applications (?:open:|close:|will close on |for .+ will open on )", line):
            if line.endswith(":"):
                warnings.append("Application date missing.")
            schedule.append(line)
            for dated in re.findall(r"\b\d{1,2} [A-Za-z]+ \d{4}\b", line):
                for fmt in ("%d %B %Y", "%d %b %Y"):
                    try:
                        dates.append(datetime.strptime(dated, fmt).date())
                        break
                    except ValueError:
                        continue
                else:
                    warnings.append(f"Could not verify date: {dated}")
    has_apply = "Apply online" in clean(body)
    if schedule or has_apply:
        opens = sum(" open" in s for s in schedule)
        closes = sum(" close" in s for s in schedule)
        rounds = sum(s.startswith("Round ") for s in schedule)
        if not closes or opens != closes or (rounds and rounds != closes):
            warnings.append("Incomplete application window. Only the printed lines are known.")
    if any(d < today for d in dates):
        warnings.append("Includes past dates. Do not roll these forward.")
    if not schedule and not review:
        warnings.append("No application window identified in the directory.")
    return dict(name=title, award_url=url, information_url=information, timing_notes=timing,
                application_lines=schedule, review_notices=review, warnings=warnings)


def parse(body, level, today, skipped=None):
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    if skipped is None:
        skipped = []
    path = "/scholarships/" + level + "-scholarships"
    if (f"<h1>{level.capitalize()} scholarships</h1>" not in body or "</html>" not in body
                or re.search(r"""rel\s*=\s*['"]?next\b|class="[^"]*pager|[?&]page=""", body, re.I)):
        raise ValueError("Incomplete or paged scholarship listing")
    articles = re.findall(r'<article [^>]*about="' + re.escape(path) + r'"[^>]*>(.*?)</article>', body, re.S)
    if len(articles) != 1 or articles[0].count("<h2>Scholarships</h2>") != 1:
        raise ValueError("Unexpected scholarship directory")
    content = articles[0].split("<h2>Scholarships</h2>")[1]
    if not content.strip():
        if re.search(r"service unavailable|unable to load|down for maintenance", body, re.I):
            raise ValueError("Directory unavailable")
        return []
    chunks = re.split(r'<h3[^>]*>(.*?)</h3>', content, flags=re.S)
    if (clean(chunks[0]) or len(chunks) // 2 != content.count("<h3")
            or any(clean(h) for h in re.findall(r'<h[12456][^>]*>(.*?)</h[12456]>', content, re.S))):
        raise ValueError("Changed scholarship headings")
    entries = [(h, b) for h, b in zip(chunks[1::2], chunks[2::2]) if clean(h) or clean(b)]
    counts = Counter(key(clean(h)) for h, _ in entries)
    rows = []
    for index, (title, block) in enumerate(entries, 1):
        name = clean(title)
        try:
            if counts[key(name)] > 1:
                raise ValueError("duplicate heading")
            rows.append(details(title, block, today))
        except ValueError:
            skipped.append(f"Entry {index} ({name or 'unknown'})")
    if not any(r["award_url"] or r["information_url"] or r["application_lines"]
               or r["review_notices"] or r["timing_notes"] for r in rows):
        raise ValueError("No verifiable scholarship entries")
    return rows


def run(argv):
    meta = provenance(BASE + "/scholarships-and-awards", OWNER, licence="Copyright Universities New Zealand")
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("level", choices=("undergraduate", "postgraduate"))
    parser.add_argument("--name", help="part of the name as listed")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.name is not None and not key(args.name):
            raise InvalidInput("Supply a non-empty scholarship name")
        meta["source_url"] = BASE + "/scholarships/" + args.level + "-scholarships"
        body = read_source(meta["source_url"])
        skipped = []
        rows = parse(body, args.level, datetime.now(NZ).date(), skipped)
        meta.update(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        selected = [r for r in rows if not args.name or key(args.name) in key(r["name"])]
        if rows and not selected:
            if skipped:
                raise ValueError("Cannot verify name in partial directory. Skipped " + ", ".join(skipped))
            raise InvalidInput("No matching name in this directory. Availability unknown.")
        meta.update(level=args.level, note=NOTE, total=len(rows) + len(skipped), returned=len(selected), paging_complete=True)
        if not rows:
            meta["note"] = "No scholarships listed. " + NOTE
        return result_envelope(selected, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"{m['publisher']} • {m['source_url']} • retrieved {m['retrieved_at']}")
        print(f"{m['returned']} of {m['total']} {m['level']} entries • {m['note']}")
        if m["partial"]:
            print("Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for r in result["results"]:
            print("\n" + r["name"])
            for line in r["timing_notes"] + r["application_lines"] + r["review_notices"] + r["warnings"]:
                print(line)
            if r["award_url"]:
                print(r["award_url"])
            if r["information_url"]:
                print("Programme information", r["information_url"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
