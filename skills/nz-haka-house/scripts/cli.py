#!/usr/bin/env python3
"""Read published Haka House visitor information."""
import argparse
from datetime import datetime, timezone
import html
import re
import json
from pathlib import Path
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402

class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


URL = "https://hakahouse.com/faq/"
OWNER = "Haka House"
LICENCE = "© Haka House. Personal extracts only under website terms. Commercial use requires a licence."
HOSTELS = (
    "auckland-city", "auckland-kroad", "bay-of-islands", "rotorua", "taupo", "wellington",
    "aoraki-mt-cook", "christchurch", "lake-tekapo", "franz-josef", "queenstown-lakefront",
    "queenstown", "wanaka",
)
QUESTIONS = {
    "WHAT TIME IS CHECK-IN AND CHECK-OUT?": "check_in_out",
    "WHAT ARE YOUR RECEPTION HOURS?": "reception",
    "CAN I ARRIVE IN THE MIDDLE OF THE NIGHT?": "late_arrivals",
    "CAN I STORE MY LUGGAGE BEFORE AND AFTER CHECK-IN?": "luggage",
    "DO YOU HAVE PARKING?": "parking",
}
SCOPE = ("Five personal-use FAQ extracts only. Local times assumed Pacific/Auckland. "
         "Hours can use mixed clock notation. Keep all late-arrival conditions even with 24-hour "
         "reception. Current hours, parking and room availability unknown.")


def url_for(hostel):
    slug = {"auckland-city": "auckland-city-faq", "queenstown-lakefront": "faqs-queenstown-lakeside"}
    return "https://hakahouse.com/" + slug.get(hostel, "faqs-" + hostel) + "/"


def parse(page, url):
    if (page.count("</html>") != 1 or empty_page.next_page(page)
            or re.search(r'class="pagination"|\ufffd', page, re.I)):
        raise ValueError("Incomplete or paged FAQ")
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', page)
    stamp, = re.findall(r'<meta property="article:modified_time" content="([^"]+)"', page)
    date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if canonical != url or date.tzinfo is None or date > datetime.now(timezone.utc):
        raise ValueError("Unexpected FAQ location or update time")
    rows = {}
    seen = set()
    for part in page.split('<div class="elementor-accordion-item">')[1:]:
        title, = re.findall(r'class="elementor-accordion-title"[^>]*>([^<]+)</a>', part)
        question = html.unescape(title).strip()
        if question not in QUESTIONS:
            continue
        button, panel = part.split("</h4>", 1)
        heading, = re.findall(r'<h4 id="([^"]+)"', button)
        target, = re.findall(r'aria-controls="([^"]+)"', button)
        answer = re.match(r'\s*<div id="([^"]+)"[^>]*role="region" aria-labelledby="([^"]+)">'
                          r'(.*?)</div>\s*</div>', panel, re.S)
        if (not answer or answer[1] != target or answer[2] != heading or target in seen
                or question in rows or re.search(r'<(?!/?(?:p|br|span)\b)', answer[3])):
            raise ValueError("Unmatched, changed or repeated answer panel")
        seen.add(target)
        content = re.sub(r"<br\s*/?>|</p>", "\n", answer[3])
        content = html.unescape(re.sub(r"<[^>]*>", "", content))
        value = "\n".join(filter(None, (line.strip() for line in content.splitlines())))
        if not value:
            raise ValueError("Empty arrival information")
        rows[question] = dict(topic=QUESTIONS[question], question=question, answer=value)
    if set(rows) != set(QUESTIONS):
        raise ValueError("Missing or renamed hostel FAQ")
    return [rows[q] for q in QUESTIONS], stamp


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("hostel", choices=HOSTELS)
    parser.add_argument("--json", action="store_true")
    url = URL
    try:
        args = parser.parse_args(argv)
        url = url_for(args.hostel)
        page = nzfetch.fetch_text(url, timeout=14, allowed_hosts={"hakahouse.com"}, same_page=True)
        rows, stamp = parse(page, url)
    except InputError as exc:
        code, message, retry = 2, str(exc), None
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"network error: {exc}", exc.retry_after
    except ValueError as exc:
        code, message, retry = 6, f"Check Haka House FAQ: {exc}", None
    else:
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(hostel=args.hostel, total=len(rows), paging_complete=True, partial=True,
                    timezone="Pacific/Auckland", scope=SCOPE)
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(f"Haka House {args.hostel} | {len(rows)} answers | Page modified {stamp}", SCOPE, sep="\n")
            for row in rows:
                print(row["question"], row["answer"], sep="\n")
            print(LICENCE, url, "Retrieved " + meta["retrieved_at"], sep="\n")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER, licence=LICENCE), retry_after=retry)))
    else:
        print(f"{url} | {message}", file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
