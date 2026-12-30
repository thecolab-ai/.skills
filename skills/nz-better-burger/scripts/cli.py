#!/usr/bin/env python3
"""Read Better Burger New Zealand branch cards and trading notes."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.betterburger.co.nz"
SOURCE = "https://" + HOST + "/locations/"
WARNING = ("Branch hours are undated, Pacific/Auckland local time. Confirm holiday hours and "
           "unclear closing times. Missing phone and service details are unknown.")
WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|<[^>]*(?:line-through|\bhidden\b|display\s*:\s*none)", re.I)


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def key(text):
    return plain(text.replace(",", " "))


def card(section):
    info, frame, rest = section.partition("<iframe")
    if ("</iframe>" not in rest or "\ufffd" in info or WITHDRAWN.search(info)
            or re.search(r"<h[1-6]\b", info, re.I)):
        raise ValueError("Incomplete or withdrawn branch details")
    address, separator, details = clean(info).partition("OPEN 7 DAYS")
    if (not frame or "maps.google.com/maps" not in rest.split(">", 1)[0] or not separator or not re.search(r"\d", address)
            or re.search(r"closed|\d(?:am|pm)\b", address, re.I)):
        raise ValueError("Missing or changed branch address or hours")
    hour = r"(?:0?[1-9]|1[0-2])"
    clock = hour + r"(?:[.:][0-5]\d)?"
    match = re.fullmatch(
        rf"(?:{clock}am|12pm|[1-9]pm)"
        rf" [–-] (?P<close>late|(?:{hour}-)?{clock}pm)"
        r"(?: (?:Phone\s*:\s*)?(?P<phone>(?:\+64|0)[0-9 -]{8,15}))?"
        r"(?: (?P<service>Open for dine in, takeaway & deliveries))?", details.strip())
    if not match:
        raise ValueError("Changed trading hours or contact details")
    return dict(address=address.strip(), hours_text="OPEN 7 DAYS " + details.strip()[:match.end("close")],
                phone=match["phone"], service_note=match["service"])


def parse(page):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
    if ("</html>" not in page or "Our Locations" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b|>Load more<|class=['"][^>]*pagination""", page, re.I)):
        raise ValueError("Incomplete directory or unexpected pagination")
    dates = [datetime.fromisoformat(d) for d in re.findall(
        r'<meta property="article:modified_time" content="([^"]+)"', page)]
    if (len(set(dates)) != 1 or dates[0].tzinfo is None or dates[0] > datetime.now(timezone.utc)):
        raise ValueError("Missing or inconsistent page dates")
    parts = re.split(r"(?=<h3\b)", page)[1:]
    sections = [part.partition("</h3>") for part in parts]
    headings = [clean(heading) if end else "" for heading, end, _ in sections]
    counts = Counter(key(name) for name in headings)
    rows, skipped = [], []
    for index, (name, (heading, _, section)) in enumerate(zip(headings, sections), 1):
        try:
            if not key(name) or counts[key(name)] != 1 or "\ufffd" in name or WITHDRAWN.search(heading):
                raise ValueError("Missing or duplicate branch name")
            rows.append(dict(branch=name, **card(section)))
        except ValueError:
            skipped.append(f"card {index} {name or 'unnamed'}")
    if not rows:
        raise ValueError("Missing or unreadable locations section")
    expected = max(page.count("OPEN 7 DAYS"), page.count("maps.google.com/maps"))
    for index in range(expected - len(headings)):
        skipped.append(f"missing branch heading {index + 1}")
    return rows, dates[0].astimezone(timezone.utc).isoformat(), skipped


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000)
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or actual.query):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def fetch():
    return parse(fetch_reply(SOURCE))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("place", help="part of branch or address")
    parser.add_argument("--json", action="store_true")

    def meta():
        return provenance(SOURCE, "Better Burger")

    try:
        args = parser.parse_args(argv)
        term = key(args.place)
        if not term:
            raise InputError("Supply a branch or address")
        directory, modified, skipped = fetch()
        rows = [r for r in directory if any(term in key(r[k]) for k in ("branch", "address"))]
        if not rows:
            if skipped:
                raise ValueError(f"Incomplete directory. Skipped {len(skipped)}: {', '.join(skipped)}")
            raise InputError("No branch or address matched in the published directory")
        return result_envelope(rows, dict(meta(), total=len(rows), listed=len(directory) + len(skipped),
                                          partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                                          paging_complete=True,
                                          page_modified=modified, latest_data=None, timezone="Pacific/Auckland", warning=WARNING))
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify locations: {exc}", meta())


def main(argv):
    result = lookup(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], SOURCE, file=sys.stderr)
    else:
        info = result["meta"]
        print("Better Burger", info["total"], "of", info["listed"], "locations")
        if info["partial"]:
            print("Partial. Skipped", info["skipped_count"], *info["skipped"])
        print("Page modified", info["page_modified"], info["warning"])
        for row in result["results"]:
            print(row["branch"], row["address"], row["hours_text"], row["phone"] or "phone unknown",
                  row["service_note"] or "service details unknown", sep=" | ")
        print(SOURCE, "retrieved", info["retrieved_at"])
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
