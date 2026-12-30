#!/usr/bin/env python3
"""Read Fruit Guys home or workplace fruit box options."""
import argparse
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urlsplit

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

BASE = "https://fruitguys.co.nz/products/"
BOXES = {"work": "large-fruit-box", "home": "fruit-box-for-home"}
OWNER = "Fruit Guys NZ Ltd"
LICENCE = "No open reuse licence identified."
WARNING = ("Undated size selector prices. Seasonal mix varies. Day options and general delivery "
           "terms may differ. Stock, postcode coverage and delivery dates unknown.")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise KeyError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def one(pattern, value):
    hits = re.findall(pattern, value, re.S)
    if len(hits) != 1 or not hits[0].strip():
        raise ValueError(f"Missing or repeated field {pattern[:48]}")
    return hits[0]


def closure(page, today):
    if 'class="fg-closure-bar' not in page:
        return None
    tag = one(r'<div\b([^>]*id="fg-closure-bar"[^>]*)>', page)
    dates = []
    for key in ("show-from", "closed-from", "hide-after"):
        raw, = re.findall(fr'data-{key}="([^"]*)"', tag)
        dates.append(date.fromisoformat(raw) if raw else None)
    start, during, end = dates
    known = list(filter(None, dates))
    if known != sorted(known):
        raise ValueError("Inconsistent banner dates")
    if (start and today < start) or (end and today > end):
        return None
    phase = "during" if during and today >= during else "before"
    banner = one(fr'<p class="fg-closure-bar__text" data-phase="{phase}"[^>]*>(.*?)</p>', page)
    message = text(one(r'<span class="fg-closure-bar__full">(.*?)</span>\s*</span>', banner))
    if not message:
        raise ValueError("Empty closure notice")
    return dict(message=message, show_from=start and start.isoformat(), closed_from=during and during.isoformat(),
                hide_after=end and end.isoformat())


def size(value, body):
    name = text(one(r'<span class="fg-choice__name">(.*?)</span>', body))
    label = text(one(r'<span class="fg-choice__meta">(.*?)</span>', body))
    match = re.fullmatch(r'(.+?) · (\$\d+(?:\.\d{2})?) (\+ GST|incl\. GST)', label)
    if not name or not match or value != f"{name} ({match[1]})" or text(body) != name + " " + label:
        raise ValueError("Check size, price or GST wording")
    return dict(size=name, description=match[1], price=match[2], gst=match[3])


def choices(page, group, skipped):
    block = one(fr'<div class="fg-choices fg-choices--{group}">(.*?)</div>', page)
    buttons = re.findall(r'<button\b([^>]*)>(.*?)</button>', block, re.S)
    if not buttons or len(buttons) != block.count("<button") or len(buttons) != block.count("</button>"):
        raise ValueError("Incomplete options")
    options = {}
    for index, (attrs, body) in enumerate(buttons, 1):
        value = None
        try:
            if group == "pill":
                value = text(body)
            else:
                value = html.unescape(one(r'data-fg-value="([^"]+)"', attrs))
            if (not value or "�" in value + body or "disabled" in attrs or "hidden" in attrs
                    or re.search(r"display\s*:\s*none|line-through|visibility\s*:\s*hidden", attrs, re.I)
                    or re.search(r"<(?:s|strike|del|template)\b"
                                 r"|<[^>]*(?:\shidden\b|display\s*:\s*none|line-through|visibility\s*:\s*hidden)", body, re.I)):
                raise ValueError("Duplicate or unavailable option")
            if group == "day" and (value not in "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()
                                   or text(body) != value[:3]):
                raise ValueError("Unexpected delivery day")
            option = size(value, body) if group == "size" else value
            if value in options:
                if options[value] is not None and options[value] != option:
                    # The same size has two prices or tax labels. Withhold both.
                    skipped.append(value)
                    options[value] = None
                skipped.append(value)
            else:
                options[value] = option
        except ValueError:
            name = re.search(r'<span class="fg-choice__name">([^<]+)</span>', body)
            skipped.append(value or (text(name[1]) if name else f"{group} option {index}"))
    verified = [option for option in options.values() if option is not None]
    if not verified:
        raise ValueError(f"No verifiable {group} options")
    return verified


def parse(page, box, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or re.search(r"""rel=['"]next|[?&]page=\d""", page)
            or not re.search(r'property="og:price:currency"\s+content="NZD"', page)):
        raise ValueError("Unexpected product or currency")
    if "�" in re.sub(r"<button\b[^>]*>.*?</button>", "", page, flags=re.S):
        raise ValueError("Unreadable product page")
    title = text(one(r'<h1 class="fg-title">(.*?)</h1>', page))
    if title != "Fruit Box for " + box.title():
        raise ValueError("Unexpected fruit box")
    skipped = []
    sizes = choices(page, "size", skipped)
    days = choices(page, "day", skipped)
    frequencies = renewal = None
    if "fg-choices--pill" in page:
        frequencies = choices(page, "pill", skipped)
        renewal = text(one(r'fg-choices--pill">(?:(?!</div>).)*</div>\s*<p class="fg-note">(.*?)</p>', page))
        if not renewal:
            raise ValueError("Missing renewal note")
    season = [text(one(fr'<p class="fg-season__{key}">(.*?)</p>', page)) for key in ("list", "note")]
    if not season[0].startswith("In season now: ") or not season[1]:
        raise ValueError("Missing seasonal information")
    info = {}
    for key, question in (("order_cutoff", "When do I need to order?"),
                          ("delivery_charge", "Is there a delivery charge?")):
        answer = one(r'<summary>' + re.escape(question) + r'</summary>\s*<div class="fg-faq__a">(.*?)</div>', page)
        info[key] = text(answer)
        if "Auckland" not in info[key] or "Courier" not in info[key]:
            raise ValueError("Incomplete Auckland or courier terms")
    return sizes, dict(product=title, day_options=days, season=season, delivery_faq=info,
                       frequency_options=frequencies, renewal_note=renewal, closure_notice=closure(page, today),
                       skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))


def fetch(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"fruitguys.co.nz"}, max_bytes=1_000_000, timeout=15,
                                        expect_json=False)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.netloc.lower().removesuffix(":443") != expected.netloc
            or actual.path.removesuffix("/") != expected.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return raw.decode("utf-8", "replace")


def run(argv):
    url = BASE + BOXES["work"]
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("box", type=plain, choices=BOXES)
    parser.add_argument("--json", action="store_true")
    try:
        box = parser.parse_args(argv).box
    except KeyError as exc:
        return error_envelope(2, exc.args[0], provenance(url, OWNER, licence=LICENCE))
    url = BASE + BOXES[box]
    meta = provenance(url, OWNER, licence=LICENCE)
    try:
        page = fetch(url)
        today = datetime.now(NZ).date()
        rows, info = parse(page, box, today)
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(info, total=len(rows), paging_complete=True, currency="NZD", timezone="Pacific/Auckland",
                    local_date=today.isoformat(), warning=WARNING)
        if info["skipped"]:
            meta["warning"] += f" Skipped {info['skipped_count']} options: " + ", ".join(info["skipped"])
        return result_envelope(rows, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Check fruit box page format: {exc}", meta)


def main(argv):
    data = run(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["product"], m["total"], "sizes on one page | NZD per box | Pacific/Auckland")
        print(m["warning"])
        if m["closure_notice"]:
            print(m["closure_notice"]["message"])
        print(*m["season"])
        for row in data["results"]:
            print(row["size"], row["description"], row["price"], row["gst"])
        print("Day options", *m["day_options"])
        if m["frequency_options"]:
            print("Frequency options", " | ".join(m["frequency_options"]))
            print(m["renewal_note"])
        print(*m["delivery_faq"].values(), sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
