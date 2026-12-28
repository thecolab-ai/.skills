#!/usr/bin/env python3
"""Look up Westinghouse Australia kitchen and laundry appliance dimensions."""
import argparse
import html
import json
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlsplit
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
NOTE = ("Sitemap modification time only. Specification date unknown. "
        "No fit, stock or sales status check.")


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


def model_code(value):
    # Preserve the suffix separator, including a trailing hyphen on a prefix.
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub("[\"'`\u02bb\u02bc\u2018-\u201f\u2032-\u2036]", "", value)
    return re.sub(r"\s*[-\u2010-\u2015\u2212]\s*", "-", value.strip())


def models(xml, skipped=None):
    if skipped is None:
        skipped = []
    root = ET.fromstring(xml)
    ns, _, tag = root.tag.partition("}")
    require(ns.removeprefix("{http://") == "www.sitemaps.org/schemas/sitemap/0.9" and tag == "urlset",
            "Invalid sitemap")
    ns += "}"
    found, seen, sections = {}, set(), set()
    for pos, entry in enumerate(root, 1):
        require(entry.tag == ns + "url", "Changed sitemap layout")
        url = entry.findtext(ns + "loc")
        if not url or "\ufffd" in url or len(entry.findall(ns + "loc")) != 1:
            skipped.append(f"Sitemap entry {pos} (missing, unreadable or ambiguous URL)")
            continue
        match = re.match(re.escape(ROOT) + f"({SECTION})/" + r"([a-zA-Z]+[0-9][a-zA-Z0-9-]*)", url)
        if not match:
            continue
        # A subpage such as /model/features/ is not a second product URL.
        if re.match(r"/[^/?#]", url[match.end():]):
            continue
        model = match[2].upper()
        sections.add(match[1].split("/")[0])
        if url != match[0].lower() + "/":
            skipped.append(f"{model} (unverified model URL at entry {pos})")
            continue
        if model in seen:
            if found.pop(model, None):
                skipped.append(f"{model} (duplicate model)")
            skipped.append(f"{model} (duplicate model at entry {pos})")
            continue
        seen.add(model)
        modified = entry.findtext(ns + "lastmod")
        try:
            require(modified and len(entry.findall(ns + "lastmod")) == 1, "Missing or ambiguous date")
            stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
            require(stamp.tzinfo and stamp <= datetime.now(timezone.utc), "Invalid sitemap date")
        except ValueError:
            skipped.append(f"{model} (unverified sitemap date)")
            continue
        found[model] = dict(model=model, category=match[1], url=url, sitemap_modified=modified)
    require(found and sections == {"cooking", "laundry", "dishwashing", "fridges-and-freezers"},
            "Incomplete appliance sitemap")
    return found


def specifications(group, section, skipped, wanted=None):
    entries = re.findall(r'<li\b([^>]*)>(.*?)</li>', group, re.S)
    require(entries and len(entries) == group.count("<li") == group.count("</li>"),
            f"Broken {section} list")
    specs, seen = {}, set()
    for pos, (attrs, body) in enumerate(entries, 1):
        labels = re.findall(r'<span class="units">([^<]+)</span>', body)
        label = plain(labels[0]) if len(labels) == 1 else ""
        if wanted and label and "\ufffd" not in label and label not in wanted:
            continue
        row = re.fullmatch(r'\s*<span class="units">[^<]+</span>\s*'
                           r'<span class="dimension">([^<]+)</span>\s*', body)
        value = plain(row[1]) if row else ""
        name = label if label and "\ufffd" not in label else f"row {pos}"
        if label in seen:
            if specs.pop(label, None):
                skipped.append(f"{section} | {name} (duplicate)")
            skipped.append(f"{section} | {name} (duplicate at row {pos})")
            continue
        seen.add(label)
        if (attrs.strip() != 'class="specification-item js-content-by-country" data-countries=""'
                or not label or not value or "\ufffd" in label + value):
            skipped.append(f"{section} | {name}")
            continue
        specs[label] = value
    return specs


def dimensions(text, item, skipped=None, capacities=None):
    if skipped is None:
        skipped = []
    require("</html>" in text, "Incomplete model page")
    page = re.sub(r"<!--.*?-->|<(script|style|svg|template)\b[^>]*>.*?</\1>", "", text, flags=re.S | re.I)
    if re.search(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])""", page, re.I):
        raise ValueError("Paginated model page")
    title = plain(one(r'<h1 class="product-details_heading_product-name[^"]*">([^<]+)</h1>', page))
    require(title and "\ufffd" not in title
            and one(r'rel="canonical" href="([^"]+)"', page).rstrip("/") == item["url"].rstrip("/")
            and one(r'data-item-model="([^"]+)"', page) == item["model"], "Different model returned")
    group = one(r'<h4 class="title">Dimensions</h4>\s*<ul class="specification-category">(.*?)</ul>', page)
    specs = specifications(group, "Dimensions", skipped)
    if capacities is not None:
        for section, wanted in (("Main oven", {"Gross capacity litres", "Useable capacity litres"}),
                                ("Product profile", {"Place settings", "Capacity"})):
            groups = re.findall(rf'<h4 class="title">{section}</h4>\s*<ul class="specification-category">(.*?)</ul>',
                                page, re.S)
            if not groups:
                continue
            try:
                group, = groups
                extra = specifications(group, section, skipped, wanted)
            except ValueError:
                skipped.append(f"{section} (unverified capacity section)")
                continue
            capacities.extend(dict(section=section, label=k, value=v) for k, v in extra.items())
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
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False,
                                       allowed_hosts={"www.westinghouse.com.au"}, timeout=14, max_bytes=3_000_000)
    actual, expected = urlsplit(final), urlsplit(url)
    if (actual.hostname != expected.hostname or actual.path.rstrip("/") != expected.path.rstrip("/")
            or any(not k.startswith("utm_") for k, _ in parse_qsl(actual.query, keep_blank_values=True))):
        raise ValueError("Redirect changed the requested sitemap or model")
    return raw.decode("utf-8", "replace")


def main(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", help="Exact model code or prefix with --list")
    parser.add_argument("--list", action="store_true", help="List matching sitemap model links only")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    retry = None
    skipped = []

    def metadata():
        return dict(provenance(url, "Westinghouse Australia", licence=RIGHTS),
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)

    try:
        args = parser.parse_args(argv)
        model = model_code(args.model)
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9-]{0,40}", model):
            raise InputError("Provide a model code such as WHE6351SA")
        model = model.upper()
        index = models(fetch(INDEX), skipped)
        if args.list:
            rows = [v for k, v in index.items() if k.startswith(model)]
            if not rows and skipped:
                raise ValueError("Skipped sitemap entries may match this prefix")
            if not rows:
                raise InputError("No matching prefix in the appliance sitemap sections")
            info = dict(note="Candidate model links only. Dates refer to sitemap entries. Availability unknown.")
        else:
            if model not in index and skipped:
                raise ValueError("Skipped sitemap entries may match this model")
            if model not in index:
                raise InputError("No exact model in the appliance sitemap sections. Try --list with a prefix.")
            item = index[model]
            url = item["url"]
            capacities = []
            rows, title = dimensions(fetch(url), item, skipped, capacities)
            info = dict(item, capacity_rows=capacities, title=title, note=NOTE, sitemap_url=INDEX)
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
    if skipped and "--json" not in argv:
        print("Skipped", len(skipped), ", ".join(skipped), file=sys.stderr)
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
            for row in capacities:
                print(row["section"], row["label"], row["value"], sep=" | ")
        print(RIGHTS)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
