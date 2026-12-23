#!/usr/bin/env python3
"""Look up Westinghouse Australia kitchen and laundry appliance dimensions."""
import argparse
import html
import json
import re
import sys
from xml.etree import ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.westinghouse.com.au/"
INDEX = ROOT + "sitemap.xml"
SECTION = (r"(?:cooking/(?:ovens|cooktops|freestanding-ovens|rangehoods|microwaves)"
           r"|dishwashing/dishwashers|fridges-and-freezers/(?:fridges|freezers)"
           r"|laundry/(?:washing-machines|dryers|washer-dryer-combo))")
RIGHTS = ("™ Westinghouse Electric Corporation. © 2026 Electrolux Home Products Pty. Ltd. "
          "All Rights Reserved. Personal non-commercial use only.")
NOTE = ("Sitemap modification time only. Specification date unknown. Dimensions section only, "
        "not installation clearances or a fit check. No stock or sales status.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def require(value, message):
    if not value:
        raise ValueError(message)


def plain(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    require(len(matches) == 1, "Missing or ambiguous product field")
    return matches[0]


def models(xml):
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.partition("}")
    require(ns.removeprefix("{http://") == "www.sitemaps.org/schemas/sitemap/0.9" and tag == "urlset",
            "Invalid sitemap")
    ns += "}"
    found = {}
    for entry in root:
        require(entry.tag == ns + "url" and len(entry.findall(ns + "loc")) == 1, "Changed sitemap entry")
        url = entry.findtext(ns + "loc")
        require(url, "Missing URL")
        match = re.fullmatch(re.escape(ROOT) + f"({SECTION})/" + r"([a-z]+[0-9][a-z0-9-]*)/", url)
        if not match:
            continue
        model = match[2].upper()
        require(model not in found and len(entry.findall(ns + "lastmod")) == 1, "Ambiguous model or date")
        modified = entry.findtext(ns + "lastmod")
        stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
        require(stamp.tzinfo and stamp <= datetime.now(timezone.utc), "Invalid sitemap date")
        found[model] = dict(model=model, category=match[1], url=url, sitemap_modified=modified)
    require({v["category"].split("/")[0] for v in found.values()} ==
            {"cooking", "laundry", "dishwashing", "fridges-and-freezers"}, "Incomplete appliance sitemap")
    return found


def dimensions(text, item):
    require("</html>" in text and "\ufffd" not in text, "Incomplete model page")
    page = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    title = plain(one(r'<h1 class="product-details_heading_product-name[^"]*">([^<]+)</h1>', page))
    require(title and one(r'rel="canonical" href="([^"]+)"', page) == item["url"]
            and one(r'data-item-model="([^"]+)"', page) == item["model"], "Different model returned")
    group = one(r'<h4 class="title">Dimensions</h4>\s*<ul class="specification-category">(.*?)</ul>', page)
    entries = re.findall(r'<li class="specification-item js-content-by-country" data-countries="">\s*'
                         r'<span class="units">([^<]+)</span>\s*<span class="dimension">([^<]+)</span>\s*</li>',
                         group)
    require(entries and len(entries) == group.count("<li") == group.count("</li>"),
            "Missing, changed or country-specific dimension row")
    specs = {}
    for key, raw in entries:
        label, value = plain(key), plain(raw)
        require(label and value and label not in specs, "Ambiguous dimensions")
        specs[label] = value
    header = re.findall(r'<span>([0-9.]+)<span class="product-details_heading-dimensions-txt">'
                        r'([^<]+)</span></span>', page)
    require(len(header) == 3, "Incomplete summary dimensions")
    for axis, name in (("W", "width"), ("D", "depth"), ("H(mm)", "height")):
        labels = (f"Total {name} (mm)", f"Total product {name} (mm)")
        totals = [specs[label].removesuffix(" mm") for label in labels if label in specs]
        require(len(totals) == 1, f"Missing or ambiguous total {name}")
        total = totals[0]
        require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", total) and float(total) > 0 and
                (total, axis) in header, f"Missing or conflicting total {name}")
    return [dict(label=k, value=v) for k, v in specs.items()], title


def fetch(url):
    return nzfetch.fetch_text(url, allowed_hosts={"www.westinghouse.com.au"}, timeout=14, max_bytes=3_000_000)


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", help="Exact model code or prefix with --list")
    parser.add_argument("--list", action="store_true", help="List matching sitemap model links only")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    retry = None

    def metadata():
        return provenance(url, "Westinghouse Australia", licence=RIGHTS)

    try:
        args = parser.parse_args(argv)
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9-]{0,40}", args.model):
            raise InputError("Provide a model code such as WHE6351SA")
        model = args.model.upper()
        index = models(fetch(INDEX))
        if args.list:
            rows = [v for k, v in index.items() if k.startswith(model)]
            if not rows:
                raise InputError("No matching prefix in the appliance sitemap sections")
            info = dict(note="Candidate model links only. Dates refer to sitemap entries. Availability unknown.")
        else:
            if model not in index:
                raise InputError("No exact model in the appliance sitemap sections. Try --list with a prefix.")
            item = index[model]
            url = item["url"]
            rows, title = dimensions(fetch(url), item)
            info = dict(item, title=title, note=NOTE, sitemap_url=INDEX)
        info.update(latest_data=None, paging_complete=True, total=len(rows), indexed_models=len(index))
        doc = result_envelope(rows, dict(metadata(), **info))
        code = 0
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        retry = exc.retry_after
        if isinstance(exc, nzfetch.Blocked):
            code, message = 4, f"network error: blocked: {exc}"
        elif url != INDEX and exc.status == 404 and not exc.limited:
            code, message = 2, "Model not found (HTTP 404)"
        elif isinstance(exc, (nzfetch.UnexpectedReply, nzfetch.ResponseTooLarge)):
            code, message = 6, f"Unexpected response: {exc}"
        else:
            code, message = 5, f"network error: {exc}"
    except (ET.ParseError, ValueError, KeyError, TypeError, RecursionError) as exc:
        code, message = 6, f"Cannot verify Westinghouse data: {exc}"
    if code:
        doc = error_envelope(code, message, metadata(), retry_after=retry)
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif code:
        print(f"Error: {message} ({url})", file=sys.stderr)
    else:
        meta = doc["meta"]
        print(f"{url} • {meta['retrieved_at']} • {meta['note']}")
        if args.list:
            print(f"{len(rows)} matches from {len(index)} model links")
            for row in rows:
                print(row["model"], row["url"], row["sitemap_modified"])
        else:
            print(f"{model} • {title} • sitemap modified {item['sitemap_modified']} • {len(rows)} rows")
            for row in rows:
                print(row["label"], row["value"], sep=" | ")
        print(RIGHTS)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
