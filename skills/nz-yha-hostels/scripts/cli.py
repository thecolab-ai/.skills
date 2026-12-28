#!/usr/bin/env python3
"""Read YHA New Zealand hostel listings, optionally filtered by town."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

OWNER = "New Zealand Youth Hostel Association"
URL = ("https://yha.co.nz/wp-json/wp/v2/pages?parent=1268,2034&per_page=20"
       "&_fields=link,modified_gmt,slug,content&_envelope=1")
NOTICE = ("YHA directory pages only. Hours in Pacific/Auckland. Page edits may be old. "
          "Current hours and facilities unverified. Read reception conditions alongside check-in.")
GROUPS = ["Guests love:", "Shared facilities:", "Entertainment and activities:", "Services:"]
PAYMENT = "In-hostel payment options:"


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


def items(section):
    entries = re.findall(r"<li\b[^>]*>(.*?)</li>", section, re.S)
    values = [clean(entry) for entry in entries]
    rest = clean(re.sub(r"<li\b.*?</li>", "", section, flags=re.S))
    if (not values or not all(values) or rest not in ("", "See all facilities")
            or len(values) != section.count("</li>") or len(values) != len(re.findall(r"<li\b", section))):
        raise ValueError("Incomplete or changed list")
    return values


def hostel(page):
    slug = page["slug"]
    link = page["link"]
    match = re.fullmatch(r"https://yha\.co\.nz/hostels/(north|south)-island-hostels/yha-([a-z-]+)/", link)
    if not match or slug != "yha-" + match[2]:
        raise ValueError("Unknown hostel URL")
    stamp = page["modified_gmt"] + "Z"
    if datetime.fromisoformat(stamp[:-1] + "+00:00") > datetime.now(timezone.utc):
        raise ValueError("Future page edit")
    body = re.sub(r"<(script|style|svg)\b.*?</\1>", "", page["content"]["rendered"], flags=re.S | re.I)
    sections = re.split(r"<h2\b[^>]*>(.*?)</h2>", body, flags=re.S)
    labels = [clean(h) for h in sections[1::2]]
    blocks = sections[2::2]
    if labels.count("details") != 1 or labels.index("details") < 1:
        raise ValueError("Missing or repeated hostel details")
    name = labels[labels.index("details") - 1]
    if not name.startswith("YHA ") or "\ufffd" in body:
        raise ValueError("Unrecognised hostel listing")

    def field(label):
        if labels.count(label) != 1:
            raise ValueError(f"Missing or repeated {label}")
        value, = items(blocks[labels.index(label)])
        return value

    start, end = labels.index("facilities") + 1, labels.index("activities")
    groups = labels[start:end]
    if groups not in (GROUPS, GROUPS + [PAYMENT]):
        raise ValueError("Unexpected facilities headings")
    return dict(name=name, town=match[2], url=link, page_modified=stamp,
                check_in=field("Check in:"), check_out=field("Check out:"),
                reception=field("Reception:"), address=field("Location: :"),
                facilities={key.rstrip(":"): items(blocks[i]) for i, key in enumerate(groups, start)})


def parse(data):
    pages, headers = data["body"], data["headers"]
    if (data["status"] != 200 or "error" in data or not isinstance(pages, list)
            or headers["X-WP-TotalPages"] != (1 if pages else 0) or headers["X-WP-Total"] != len(pages)):
        raise ValueError("Directory unavailable, truncated or paginated")
    if not pages:  # WordPress answers the same way when the parent pages have moved.
        raise ValueError("No hostel pages under the known directory pages")
    rows = [hostel(page) for page in pages]
    if len({r["town"] for r in rows}) != len(rows):
        raise ValueError("Duplicate listing")
    return sorted(rows, key=lambda row: row["town"])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("town", nargs="?", help="Exact town from the directory, e.g. Taupō")
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL, OWNER, licence="Copyright " + OWNER)
    try:
        args = parser.parse_args(argv)
        town = None
        if args.town is not None:
            town = plain(args.town)
            if not re.fullmatch("[a-z]+( [a-z]+)*", town):
                raise InputError("Supply a town name or omit it for all YHA listings")
        data = nzfetch.fetch_json(URL, timeout=15, max_bytes=2_000_000, allowed_hosts={"yha.co.nz"}, same_page=True)
        if isinstance(data, dict) and data.get("status") in (401, 403, 429):
            raise nzfetch.Blocked(f"YHA API refused request (HTTP {data['status']})")
        empty_page.no_error(data)
        rows = parse(data)
        results = [r for r in rows if town is None or town == plain(r["town"])]
        if not results:
            raise InputError("No matching YHA listing. Available towns: " + ", ".join(r["town"] for r in rows))
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
    except (ValueError, KeyError, TypeError) as exc:
        code, message, retry = 6, f"Unable to verify YHA directory: {exc}", None
    else:
        meta.update(total=len(rows), returned=len(results), paging_complete=True,
                    notice=NOTICE, latest_data=max(r["page_modified"] for r in results))
        if args.json:
            print(json.dumps(result_envelope(results, meta), ensure_ascii=False))
        else:
            print(f"{len(results)} of {len(rows)} | {meta['notice']}")
            for r in results:
                print(r["name"], r["address"], sep=" | ")
                print("Check in {check_in} | Check out {check_out} | Reception {reception}".format(**r))
                for label, values in r["facilities"].items():
                    print(label, " | ".join(values), sep=" – ")
                print(r["url"], "edited", r["page_modified"])
            print(URL, "retrieved", meta["retrieved_at"])
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, meta, retry_after=retry)))
    else:
        print(f"{URL} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
