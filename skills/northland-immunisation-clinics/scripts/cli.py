#!/usr/bin/env python3
"""Read Health NZ's published Northland community immunisation schedules."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.healthnz.govt.nz"
URL = "https://www.healthnz.govt.nz/hospitals-services/hospitals/northland/community-clinics/community-immunisation-clinics-northland"
OWNER = "Health New Zealand | Te Whatu Ora"
NOTICE = ("Clinics subject to change. Schedules may be outdated. Times local NZST/NZDT. "
          "Next date, holiday hours, availability and eligibility unknown. Email links omitted.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))


def schedule(area, body):
    if (body.count('class="accordion-body"') != 1 or "</div>" not in body
            or len(re.findall(r"<p\b", body)) != body.count("</p>")
            or len(re.findall(r"<li\b", body)) != body.count("</li>")):
        raise ValueError("Incomplete schedule")
    content = re.sub(r'<a\b(?![^>]*href="(?:https://|tel:))[^>]*>.*?</a>', "[contact omitted]", body, flags=re.S)
    content = content.replace('<span class="sr-only">external link</span>', "")
    lines = [clean(piece) for piece in re.split(r"</(?:li|p)>", content) if clean(piece)]
    links = [html.unescape(url) for url in re.findall(r'<a\b[^>]*href="(https://[^"]+)"', content)]
    if not area or not lines or any("@" in line for line in lines):
        raise ValueError("Missing or unexpected schedule text")
    warning = None
    if "one-off" in " ".join(lines).lower():
        warning = "One-off event listed alongside recurring hours. Its date and recurrence are unconfirmed."
    if not re.search(r"\d(?:am|pm)\b", " ".join(lines), re.I):
        if not links:
            raise ValueError("No verifiable times or schedule link")
        warning = "Times unknown. See linked provider schedule."
    return dict(area=area, schedule=lines, links=links, warning=warning)


def parse(page):
    if ("</html>" not in page or "Northland community immunisation clinic schedules" not in page
            or re.search(r'rel="next"|>Load more<', page, re.I)):
        raise ValueError("Incomplete Northland page")
    stamp, = re.findall(r'Last updated&nbsp;</span>\s*<time datetime="([^"]+)"', page)
    if date.fromisoformat(stamp) > datetime.now(NZ).date():
        raise ValueError("Future page update")
    parts = re.split(r"<h2\b[^>]*>(.*?)</h2>", page, flags=re.S)
    block, = [b for h, b in zip(parts[1::2], parts[2::2]) if clean(h) == "Community immunisation clinic schedules"]
    headings = re.split(r'<h3 class="accordion-header">(.*?)</h3>', block, flags=re.S)
    rows = [schedule(clean(h), b) for h, b in zip(headings[1::2], headings[2::2])]
    if (not rows or len(rows) != block.count("<h3") or len(rows) != block.count('class="accordion-body"')
            or len(rows) != len({r["area"] for r in rows})):
        raise ValueError("Missing or duplicate area")
    return stamp, rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="area, venue or wording in the schedule")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = fold((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Supply non-empty search text")
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=3000000)
        stamp, rows = parse(page)
        selected = [r for r in rows if any(term in fold(x) for x in [r["area"], *r["schedule"]])]
        if not selected:
            raise Invalid("No matching area schedules. Omit --search to see all areas.")
        meta = provenance(URL, OWNER, latest_data=stamp, licence="© Health NZ or Crown. CC BY 4.0 with exclusions. Reformatted.")
        meta.update(page_updated=stamp, areas=len(rows), returned=len(selected), total=len(selected),
                    paging_complete=True, notice=NOTICE)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify clinic schedules ({exc}). Check Health NZ.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| updated", meta["page_updated"], "|", meta["total"], "of", meta["areas"], "areas")
        print(NOTICE)
        for row in data["results"]:
            print(row["area"], row["warning"] or "")
            for line in [*row["schedule"], *row["links"]]:
                print("  ", line)
        print(meta["licence"], URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
