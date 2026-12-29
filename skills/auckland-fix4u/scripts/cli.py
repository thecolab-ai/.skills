#!/usr/bin/env python3
"""Read one dated FIX4U Auckland price table by model label."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from source_markup import visible_html
import nztime
from provenance import error_envelope, provenance, result_envelope

# The rel attribute can contain several space-separated tokens in any order.
NEXT_REL = r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?)?next(?=[\s"'/>])"""
HOST = "fix4u.co.nz"
BASE = "https://" + HOST + "/"
TABLES = {
    "iphone-screen": ("iphone-screen", 44, ["iPhone model", "TFT LCD", "OLED"]),
    "iphone-battery": ("iphone-battery", 32, ["iPhone model", "Battery replacement"]),
    "samsung-screen": ("samsung-screen", 83, ["Samsung model", "OEM", "OLED", "LCD"]),
    "samsung-battery": ("samsung-battery", 63, ["Samsung model", "Battery replacement"]),
    "ipad": ("ipad-repair", 31, ["iPad model", "Glass / touch", "LCD", "Battery", "Charging port", "Home button"]),
    "other": ("huawei-oppo-lg-surface-repair", 49, ["Model", "Screen", "OEM screen", "Battery", "Charging port"]),
}
NOTE = ("Indicative NZD prices including GST. Final quote and parts availability unknown. "
        "Keep full grouped labels. A missing price means unlisted.")
UNSAFE = re.compile(r"\ufffd|<(?:del|s|strike)\b|\bhidden\b|display\s*:\s*none|line-through", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def price(value, column):
    value = clean(re.sub(r'<a [^>]*><u>Book</u></a>\s*$', '', value))
    if value == "—":
        return None
    pattern = r"\$[1-9][0-9]*(?:\.[0-9]{2})?"
    if column == "Screen":
        pattern += "(?: OLED)?"
    if not re.fullmatch(pattern, value):
        raise ValueError("unrecognised amount or qualifier")
    return value


def model_key(label):
    return plain(label).replace("+", "plus").replace(" ", "")


def matches_model(term, label):
    """Keep substring searches and expand shorthand within displayed groups."""
    model = plain(label)
    if term in model:
        return True
    aliases = [model]
    grouped = re.match(r"^(iphone|galaxy note|galaxy|huawei|ipad mini) (.+)$", model)
    if grouped:
        family, members = grouped.groups()
        aliases.extend(f"{family} {member}" for member in members.split(" / ")[1:])
    if model.startswith("galaxy "):
        for name in aliases.copy():
            aliases.extend(["samsung " + name, "samsung " + name.removeprefix("galaxy ")])
    if model.startswith("surface "):
        aliases.append(re.sub(r" \d+ or (20\d\d)$", r" \1", model))
        aliases.extend("microsoft " + name for name in aliases.copy())
    # The size precedes the generation on some iPads. Preserve every size
    # when the shop lists the same generation in multiple rows.
    ipad = re.match(r"^(ipad(?: air| pro| mini)?)(?: \d+(?:\.\d+)? inch)? \(([^),]+)", model)
    if ipad:
        family, generations = ipad.groups()
        aliases.append(f"{family} {model.partition('(')[2]}")
        for generation in generations.split(" / "):
            if re.fullmatch(r"\d+(?:st|nd|rd|th)", generation):
                generation += " gen"
            aliases.append(f"{family} {generation.removeprefix('air ')}")
    for year in re.findall(r"\b20\d\d\b", model.partition("(")[2]):
        aliases.append(model.partition("(")[0] + year)
    if model.startswith(("iphone ", "ipad ")):
        aliases.extend("apple " + name for name in aliases.copy())
    key = model_key(term)
    return any(key in model_key(name) for name in aliases)


def parse(page, category, today, skipped=None):
    page = visible_html(page, prices=True, retain_hidden=r'<tr\b')
    if skipped is None:
        skipped = []
    _, expected, headings = TABLES[category]
    if ("FIX4U" not in page or "</html>" not in page or page.count("<table") != 1
            or re.search(NEXT_REL + r"""|next page|load more""", page, re.I)):
        raise ValueError("missing, changed or paged list")
    updated, = re.findall(r'<p class="f4u-updated">(.*?)</p>', page, re.S)
    stamp = re.fullmatch(r"Price list updated ([A-Za-z]+ [0-9]{4})\. All prices are in NZD and include GST\."
                         r"(?: Prices are indicative only\.)?", clean(updated))
    if not stamp or UNSAFE.search(updated):
        raise ValueError("missing month or changed currency and tax terms")
    month = datetime.strptime(stamp[1], "%B %Y")
    if month.date() > today:
        raise ValueError("stale or future price month")
    fine, = re.findall(r'<div class="f4u-fine">(.*?)</div>', page, re.S)
    if "inspection" not in clean(fine) or UNSAFE.search(fine):
        raise ValueError("changed inspection terms")
    note = NOTE
    if re.search(r"repairs are covered by fix4us 3 month repair warranty\s*\.", plain(clean(fine))):
        note += " The list cites FIX4U’s 3-month repair warranty."
    if (today.year - month.year) * 12 + today.month - month.month >= 12:
        note += " Prices are at least a year old and may have changed."
    if category == "iphone-screen":
        if "third-party TFT LCD and OLED parts only" not in clean(page):
            raise ValueError("unverified iPhone screen types")
        note += " Third-party screens only."
    elif category == "other":
        if "For Surface Go models the charging figure is for a charging issue." not in clean(fine):
            raise ValueError("unverified Surface Go charging terms")
        note += " Surface Go charging prices refer to a charging issue. Port replacement is unconfirmed."
    (head, body), = re.findall(r"<table>\s*<thead>(.*?)</thead>\s*<tbody>(.*?)</tbody>\s*</table>", page, re.S)
    labels = [clean(x) for x in re.findall(r'<th scope="col">(.*?)</th>', head, re.S)]
    if labels != headings or head.count("<th") != len(headings) or UNSAFE.search(head):
        raise ValueError("changed repair columns")
    records = re.findall(r"<tr([^>]*)>(.*?)</tr>", body, re.S)
    if len(records) != body.count("<tr") or len(records) != body.count("</tr>"):
        raise ValueError("truncated table row")
    series, group = None, None
    rows = []
    counts = Counter(clean(m) for m in re.findall(r'<th scope="row">(.*?)</th>', body, re.S))
    for attrs, record in records:
        if 'class="f4u-sep"' in attrs:
            key, = re.findall(r'data-series="([^"]+)"', attrs)
            (span, label), = re.findall(r'<th colspan="([0-9]+)">(.*?)</th>', record, re.S)
            series, group = key, clean(label)
            if int(span) != len(labels) or not group or "<td" in record or UNSAFE.search(attrs + record):
                raise ValueError("invalid series heading")
            continue
        models = re.findall(r'<th scope="row">(.*?)</th>', record, re.S)
        model = clean(models[0]) if len(models) == 1 else ""
        try:
            key, = re.findall(r'data-series="([^"]+)"', attrs)
            cells = re.findall(r'<td(?: class="f4u-na")?>(.*?)</td>', record, re.S)
            if (key != series or not model or counts[model] != 1 or 'data-model="' not in attrs
                    or len(cells) != len(labels)-1 or record.count("<td") != len(cells)
                    or UNSAFE.search(attrs + record)):
                raise ValueError("missing model, series or repair cell")
            values = {k: price(v, k) for k, v in zip(labels[1:], cells)}
            if not any(values.values()):
                raise ValueError("no price for model")
        except ValueError:
            skipped.append(model or f"Model row {len(rows) + len(skipped) + 1}")
            continue
        rows.append(dict(series=group, model=model, prices=values))
    if len(rows) + len(skipped) != expected:
        raise ValueError("changed model count")
    return month.strftime("%Y-%m"), rows, note


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    expected, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != expected.scheme or actual.hostname != expected.hostname
            or actual.port not in (None, 443) or actual.username is not None
            or actual.path.removesuffix("/") != expected.path.removesuffix("/")
            or actual.query != expected.query):
        raise ValueError("Source redirected to a different page or query")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("category", choices=TABLES)
    parser.add_argument("model", help="substring of displayed model label")
    parser.add_argument("--json", action="store_true")
    url = BASE + "repair-prices/"

    def meta():
        return provenance(url, "FIX4U", licence="All rights reserved")

    try:
        args = parser.parse_args(argv)
        url = BASE + TABLES[args.category][0] + "-prices/"
        term = plain(args.model)
        if not term:
            raise InputError("Supply model text")
        page = fetch_text(url, allowed_hosts=[HOST], timeout=20, max_bytes=700_000)
        skipped = []
        month, rows, note = parse(page, args.category, nztime.now().date(), skipped)
        matches = [r for r in rows if matches_model(term, r["model"])]
        info = dict(meta(), category=args.category, latest_data=month, returned=len(matches),
                    total=len(rows) + len(skipped), paging_complete=True, note=note,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
        if skipped and not matches:
            return error_envelope(6, "No verified match in incomplete price list", info)
        if not matches:
            raise InputError("No matching label. Try a shorter model fragment for grouped rows.")
        return result_envelope(matches, info)
    except InputError as exc:
        return error_envelope(2, str(exc), meta())
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta(), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify FIX4U prices ({exc})", meta())


def main(argv):
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
        return data.get("error", {}).get("code", 0)
    if data["meta"].get("partial"):
        print(f"Skipped {data['meta']['skipped_count']}:", ", ".join(data["meta"]["skipped"]), file=sys.stderr)
    if "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print("FIX4U", info["category"], info["latest_data"], "•", info["returned"], "of", info["total"])
        print(info["note"])
        for row in data["results"]:
            print(row["series"], "•", row["model"])
            for name, value in row["prices"].items():
                print(" ", name, value or "unlisted")
        print(info["source_url"], "retrieved", info["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
