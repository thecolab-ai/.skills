#!/usr/bin/env python3
"""Read City of Launceston parking locations, rates and notices."""
import html
import unicodedata
import argparse
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

OWNER = "City of Launceston"
HOST = "www.launceston.tas.gov.au"
URL = f"https://{HOST}/Roads-and-Parking/Parking/Parking-Locations-and-Fees"
WARNING = ("Page update and fee dates unknown. Figures may be stale. Dollar signs assumed AUD. "
           "Keep notices with their printed dates and exceptions. No confirmation of access or availability.")
PANEL = '<div class="oc-wysiwyg-container-panel">'
CONTENT = '<div class="oc-wysiwyg-container-panel-content">'
# HTML rel is a space-separated list of link types.
PAGING = re.compile(
    r"""(?<![\w-])rel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])"""
    r"""|\bhref\s*=\s*["']?[^"'<>\s]*(?:[?&](?:amp;)?page=|/page/)\d""", re.I
)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1500000)
    target = urlsplit(final)
    source = urlsplit(url)
    if (target.scheme != source.scheme or target.hostname != source.hostname or target.query
            or target.path.removesuffix("/") != source.path.removesuffix("/")):
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", raw)).replace("\u200b", "").split())


def location_text(value):
    # The free parking panels use different spellings from the location headings.
    text = plain(value).replace("(", " ").replace(")", " ")
    text = re.sub(r"\bst\b\.?", "street", text)
    text = re.sub(r"\brd\b\.?", "road", text)
    text = re.sub(r"\brivers? edge(?: at)?\b", "river edge", text)
    return " ".join(text.replace("cimetiere", "cimitiere").split())


def unreadable(raw):
    return "\ufffd" in raw or re.search(r"<(?:iframe|s|strike|del)\b|line-through", raw, re.I)


def lines(raw):
    if unreadable(raw):
        raise ValueError("Unreadable or struck content")
    blocks = re.split(r"<(?:br|/?(?:h[1-6]|li|div|p|td|tr))\b[^>]*>", raw, flags=re.I)
    return [text for block in blocks if (text := clean(block))]


def locations(panels):
    for panel in panels:
        head, body = panel.split(CONTENT)
        headings = re.findall(r"<h2>(.*?)</h2>", head, re.S)
        name = clean(headings[0]) if len(headings) == 1 else ""
        if not name or clean(head) != name or unreadable(head):
            yield clean(head), ""
            continue
        # Memorial Hall and the aquatic centre have different limits in one panel.
        parts = re.split(r"<h3>(.*?)</h3>", body, flags=re.S)
        if len(parts) == 1:
            if name == "Leisure and Aquatic Centre" or "<h3" in body:
                raise ValueError("Missing parking subheadings")
            yield name, body
        else:
            if (clean(parts[0]) or len(parts) < 5 or len(parts)//2 != body.count("<h3")
                    or len(parts)//2 != body.count("</h3>")):
                raise ValueError("Incomplete parking subheadings")
            for title, detail in zip(parts[1::2], parts[2::2]):
                yield clean(title), "" if unreadable(title) else detail


def parse(page, query):
    if "</html>" not in page or f'<link rel="canonical" href="{URL}"' not in page:
        raise ValueError("Unexpected or incomplete page")
    main, = re.findall(r"<!--normalTemplateStart-->(.*?)<!--normalTemplateEnd-->", page, re.S)
    if (PAGING.search(page)
            or re.search(r"page-numbers|pagination|load more", main, re.I)
            or main.count(PANEL) != main.count(CONTENT) or main.count(PANEL) != main.count("<h2")):
        raise ValueError("Changed or paginated parking directory")
    parks, rest = main.split('<span class="emphasis-box-2">Parking machines</span>')
    machines, _ = rest.split('<span class="emphasis-box-2">Car parks</span>')
    machine_lines = lines(machines)
    if (not any("$" in line for line in machine_lines) or "public holidays" not in clean(machines).lower()
            or any("machines:" in line and "$" not in line for line in machine_lines)):
        raise ValueError("Missing parking machine details")
    front, *panels = parks.split(PANEL)
    index, = [i for i, p in enumerate(panels) if "<h2>FREE parking</h2>" in p]
    notices = lines(front + "".join(panels[:index+1]))
    if "public holidays" not in " ".join(notices).lower():
        raise ValueError("Missing general free parking conditions")
    rows, skipped, seen = [], [], set()
    total = 0
    alternate = location_text(query)
    for name, body in locations(panels[index+1:]):
        total += 1
        try:
            details = lines(body)
            text = " ".join(details)
            if (not name or name in seen or not re.search(r"\$\d|free .{0,25}hour parking", text, re.I)
                    or not re.search(r"\d\s*(?:am|pm)\b", text, re.I)
                    or re.search(r"\$(?!\d+(?:\.\d{2})?(?!\d|\.\d))", text)):
                raise ValueError("Unverified rates or hours")
        except ValueError:
            skipped.append(name or f"location {total}")
            continue
        seen.add(name)
        if query in plain(name) or (alternate and alternate in location_text(name)):
            warning = None
            if re.search(r"\b7am to 5:30am\b", text, re.I):
                warning = "Council prints 7am to 5:30am. End time unclear. Do not infer a corrected time."
            rows.append(dict(name=name, details=details, warning=warning))
    if not total:
        raise ValueError("Missing car park locations")
    if not rows:
        if skipped:
            raise ValueError("No verifiable match. Skipped " + ", ".join(skipped))
        raise Invalid("No matching council car park")
    meta = provenance(URL, OWNER)
    meta.update(page_updated=None, timezone="Australia/Hobart", currency="AUD", warning=WARNING,
                notices_and_free_parking=notices, parking_machines=machine_lines,
                returned=len(rows), total=total, skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped), paging_complete=True)
    return result_envelope(rows, meta)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="Case-insensitive car park name fragment")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.name is not None and not plain(args.name):
            raise Invalid("Supply text or omit --name")
        page = fetch_text(URL)
        return parse(page, plain(args.name))
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify car parks: {exc}", provenance(URL, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "locations.", m["timezone"], m["warning"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], ", ".join(m["skipped"]))
        for row in data["results"]:
            print("", row["name"], *row["details"], sep="\n")
            if row["warning"]:
                print(row["warning"])
        print("", *m["notices_and_free_parking"], "", "Parking machines", *m["parking_machines"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
