#!/usr/bin/env python3
"""Read one full-size IKEA Australia store's published schedules."""
import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.ikea.com/au/en/stores/"
STORES = {
    "adelaide": "Australia/Adelaide", "canberra": "Australia/Sydney",
    "logan": "Australia/Brisbane", "marsden-park": "Australia/Sydney",
    "north-lakes": "Australia/Brisbane", "perth": "Australia/Perth",
    "rhodes": "Australia/Sydney", "richmond": "Australia/Melbourne",
    "springvale": "Australia/Melbourne", "tempe": "Australia/Sydney",
}
NOTE = ("Store-local time. No schedule update date. Unlisted exceptions and current opening "
        "are unknown. Store exceptions may not apply to individual departments.")
TIME = r"(?:0?[1-9]|1[0-2]):[0-5][0-9] [ap]m"
TIMES = TIME + " - " + TIME
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def section_rows(title, body):
    rows = re.findall(r'<li(?: class="hnf-store__hidden")?><strong>(.*?)</strong>(.*?)</li>', body, re.S)
    require(rows and len(rows) == body.count("<li") == body.count("</li>"), "Incomplete " + title)
    result = []
    weekdays = []
    for raw, rest in rows:
        label, detail = plain(raw), plain(rest)
        require(label, "Empty schedule label")
        if title in ("Closed", "Exceptional hours"):
            datetime.strptime(label, "%d/%m/%Y")
            if title == "Exceptional hours":
                require(re.search(TIMES, detail),
                        "Missing exceptional times")
        elif label.split(", ")[0].split(" - ")[0] in DAYS:
            require(detail, "Missing department hours")
            if title == "Store":
                require(re.fullmatch(TIMES + "|Closed", detail), "Unexpected store hours")
                for group in label.split(", "):
                    parts = group.split(" - ")
                    require(len(parts) <= 2 and all(p in DAYS for p in parts), "Invalid weekday")
                    start, end = DAYS.index(parts[0]), DAYS.index(parts[-1])
                    require(start <= end, "Invalid weekday range")
                    weekdays.extend(DAYS[start:end + 1])
        result.append(dict(label=label, detail=detail or None))
    if title == "Store":
        require(sorted(weekdays) == sorted(DAYS), "Store hours do not cover one week")
    return result


def parse(page, slug):
    url = ROOT + slug + "/"
    require(f'<link rel="canonical" href="{url}"' in page and "</html>" in page and "\ufffd" not in page,
            "Unexpected or incomplete store page")
    visible = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I)
    address = re.findall(r"<h3>Address</h3><p><span>([^<]+)</span><br/><span>(.*?)</span></p>", visible, re.S)
    require(len(address) == 1, "Missing store address")
    name, location = map(plain, address[0])
    require(name.casefold() == "ikea " + slug.replace("-", " ") and re.search(r"\b\d{4}$", location),
            "Wrong branch or missing postcode")
    heading = '<h2 class="hnf-store__container__title">Opening hours</h2>'
    require(visible.count(heading) == 1, "Opening hours panel missing or repeated")
    body, end, _ = visible.split(heading)[1].partition("</section>")
    require(end and 'rel="next"' not in body, "Incomplete hours panel")
    blocks = re.findall(r"<h3>([^<]+)</h3><ol>(.*?)</ol>", body, re.S)
    require(len(blocks) == body.count("<h3") == body.count("<ol") == body.count('class="hnf-store__container__block"'),
            "Changed hours section layout")
    sections = []
    for raw, block in blocks:
        title = plain(raw)
        require(title and title not in {s["section"] for s in sections}, "Missing or duplicate section")
        sections.append(dict(section=title, entries=section_rows(title, block)))
    require({"Store", "Restaurant", "Click and Collect"} <= {s["section"] for s in sections},
            "Expected store, restaurant and collection schedules")
    return sections, dict(store=name, address=location, timezone=STORES[slug], show_more="Show more" in plain(body))


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("store", choices=sorted(STORES), type=lambda s: "-".join(s.lower().split()))
    parser.add_argument("--json", action="store_true")
    url = ROOT
    retry = None

    def metadata():
        return provenance(url, "IKEA Australia", licence="© Inter IKEA Systems B.V. Personal non-commercial use only.")

    try:
        slug = parser.parse_args(argv).store
        url = ROOT + slug + "/"
        page = nzfetch.fetch_text(url, timeout=10, allowed_hosts={"www.ikea.com"}, max_bytes=5_000_000)
        rows, info = parse(page, slug)
        note = NOTE
        if info["show_more"]:
            note += " Show more control present. Only embedded rows returned, possibly partial."
        doc = result_envelope(rows, dict(metadata(), **info, total_sections=len(rows), latest_data=None,
                                         paging_complete=not info["show_more"], note=note))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked, try a home connection: {exc}"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Invalid store response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except ValueError as exc:
        code, message = 6, f"Unexpected IKEA page: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{meta['store']} • {meta['address']} • {meta['timezone']}")
        print(f"{url} • {meta['retrieved_at']} • {meta['total_sections']} sections")
        print(meta["note"])
        for row in doc["results"]:
            print(row["section"])
            for entry in row["entries"]:
                print("  " + entry["label"] + "  " + (entry["detail"] or ""))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
