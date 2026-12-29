#!/usr/bin/env python3
"""Read HiKOKI Australia's cordless outdoor equipment list or a model's Specifications table."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "hikokipowertools.com.au"
BASE = f"https://{HOST}"
INDEX = BASE + "/ope/cordless/"
OWNER = "HiKOKI Power Tools Australia"
MODEL = r"[A-Z0-9]+(?:\([A-Z0-9]+\))?"
NOTE = ("Source date unknown. Specifications may be stale. Retain the printed units, qualifiers and notes. "
        "No compatibility or stock checks.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def fetch(url):
    data, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=800000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested resource")
    return data.decode("utf-8-sig")


def content(page):
    require("</html>" in page and not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=|/page/\d+""", page, re.I),
            "Truncated or paginated page")
    body, = re.findall(r'<main id="contents">(.*?)</main>', page, re.S)
    return body


def listing(page):
    page = visible_html(page)
    body = content(page)
    require("Cordless - Outdoor Power Equipment (OPE)" in body, "Unexpected category")
    grid, = re.findall(r'<div class="category-list">(.*?)<div class="main-content">', body, re.S)
    cards = re.findall(r'<a\b([^>]*)>(.*?)</a>', grid, re.S)
    require(cards and len(cards) == grid.count("</a>") == len(re.findall(r"<a\b", grid)), "Incomplete tool list")
    rows, skipped, seen = [], [], set()
    for pos, (attrs, card) in enumerate(cards, 1):
        names = re.findall(r'<div class="category-name">([^<]+)</div>', card)
        codes = re.findall(r"data-bv-product-id='([^']+)'", card)
        title = clean(names[0]) if len(names) == 1 else ""
        model = codes[0].strip() if len(codes) == 1 else ""
        try:
            path, = re.findall(r'href="(/ope/cordless/[a-z0-9-]+/)"', attrs)
            require(title and "\ufffd" not in title and re.fullmatch(MODEL, model) and model not in seen and
                    f"data-bv-redirect-url='{path}'" in card, "Unverified tool listing")
            rows.append(dict(title=title, model=model, url=BASE + path))
            seen.add(model)
        except ValueError:
            skipped.append(dict(position=pos, name=model or title or f"Listing {pos}"))
    require(rows, "No readable model numbers")
    return rows, skipped


def table_rows(table, skipped=None):
    # Retain row order. Repeat only labels with an explicit rowspan.
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    require(rows and len(rows) == table.count("<tr") == table.count("</tr>"), "Incomplete table rows")
    output, remaining, group, width = [], 0, None, None
    for pos, row in enumerate(rows, 1):
        cells = re.findall(r"<td\b([^>]*)>(.*?)</td>", row, re.S)
        require(cells and len(cells) == row.count("<td") == row.count("</td>") and
                not re.search(r"<(?:th|s|strike|del)\b|line-through|\ufffd", row, re.I), "Changed table cells")
        values = [clean(raw) or None for _, raw in cells]
        spans = re.findall(r'colspan="([23])"', row)
        require(len(spans) == row.count("colspan"), "Unknown column span")
        count = len(cells) + int(bool(remaining)) + sum(int(x) - 1 for x in spans)
        width = width or count
        require(count == width and width in (2, 3), "Inconsistent specification width")
        if remaining:
            require("rowspan" not in row, "Overlapping row spans")
            values.insert(0, group)
            remaining -= 1
        if "rowspan" in row:
            span, = re.findall(r'rowspan="([1-9]\d*)"', cells[0][0])
            require(len(values) == 3 and values[0] and row.count("rowspan") == 1, "Unsupported spanning cells")
            group, remaining = values[0], int(span) - 1
        if len(values) == 1:
            require(values[0] and (values[0].startswith("*") or values[0] == "TECHNICAL DATA"),
                    "Missing specification value")
        else:
            # Only skip an isolated field when column and group alignment are intact.
            if skipped is not None and not all(values[1:]):
                name = " / ".join(v for v in values[:-1] if v)
                skipped.append(dict(position=pos, name=name or f"Specification {pos}"))
                continue
            require(len(values) in (2, 3) and all(values[1:]) and (values[0] or len(values) == 3),
                    "Missing specification field")
        output.append(values)
    require(not remaining and any(len(r) > 1 for r in output), "Incomplete specifications")
    return output


WITHDRAWN = re.compile(r"<(?:s|strike|del)\b|line-through", re.I)
HIDDEN = re.compile(r"<(?:template|script|style)\b|<[^>]*(?:\bhidden\b|display\s*:\s*none|"
                    r"visibility\s*:\s*collapse|\bd-none\b)", re.I)


def product(page, row, skipped):
    page = visible_html(page, retain_hidden=r'<(?:span|table|td|tr)\b')
    body = content(page)
    (title, model), = re.findall(r'<h2 [^>]+>\s*([^<]+)<span class="a-ttl_txt">([^<]+)</span>', body)
    require(clean(title) == row["title"] and clean(model) == row["model"], "Different product or model")
    notice, = re.findall(r'<div class="recall-notice">(.*?)</div>', body, re.S)
    require(not notice.strip(), "Check the notice on the product page")
    description = body.split("Specifications", 1)[0]
    heading, _, details = description.partition("</h2>")
    packages = re.findall(r'<span class="a-ttl_txt f-mt5">(.*?)</span>', heading, re.S)
    package = clean(packages[0]) if len(packages) == 1 else ""
    row["package"] = None
    if package and not (WITHDRAWN.search(heading) or HIDDEN.search(heading)):
        row["package"] = package.replace(" .", ".")
    lists = re.findall(r'<p><strong>Includes:</strong></p>\s*<ul>(.*?)</ul>', details, re.S)
    row["includes"] = None
    if (len(lists) == 1 and not re.search(r'<(?!/?li>)', lists[0])
            and not WITHDRAWN.search(details) and not HIDDEN.search(details)):
        items = [clean(v) for v in re.findall(r'<li>(.*?)</li>', lists[0], re.S)]
        if items and all(items) and len(items) == lists[0].count("<li>") == lists[0].count("</li>"):
            row["includes"] = items
    header, = re.findall(r"<h3\b[^>]*>\s*Specifications\s*</h3>(.*?)</section>", body, re.S)
    if WITHDRAWN.search(header):
        return None, "Possibly withdrawn specifications. Check the product page."
    if HIDDEN.search(header):
        return None, "Possibly hidden specification content. Check the visible table on the product page."
    (before, table, after), = re.findall(r'<div class="m-table">(.*?)<table\b[^>]*>(.*?)</table>(.*?)</div>',
                                         header, re.S)
    require(header.count("<table") == 1, "Unexpected specification layout")
    if clean(before) or clean(after):
        return None, "Unverified text beside specifications. Check the model before use. " + clean(before + after)
    try:
        return table_rows(table, skipped), None
    except ValueError as exc:
        skipped.clear()
        return None, str(exc)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("model", nargs="?", help="Exact model code from the outdoor category, including suffix")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        code = None if args.model is None else plain(args.model).replace(" ", "").upper()
        if code is not None and not re.fullmatch(MODEL, code):
            raise Invalid("Enter a listed model code including suffix")
        rows, skipped = listing(fetch(url))
        total = len(rows) + len(skipped)
        warning = None
        missing_specs = []
        if code:
            matches = [r for r in rows if r["model"] == code]
            if not matches:
                # Some suffixes appear in parentheses on the listing and after a dash elsewhere.
                def compact(s):
                    return s.replace("(", "").replace(")", "")

                matches = [r for r in rows if compact(r["model"]) == compact(code)]
                if len(matches) > 1:
                    raise Invalid("Ambiguous suffix. Copy the full listed model code.")
            if not matches:
                if skipped:
                    raise ValueError("No verifiable match in partial category")
                raise Invalid("No matching model in the cordless outdoor category")
            row, = matches
            url = row["url"]
            row["specifications"], warning = product(fetch(url), row, missing_specs)
            rows = [row]
        meta = provenance(url, OWNER, licence="© Koki Holdings Co., Ltd. All rights reserved.")
        meta.update(category_url=INDEX, total=total, returned=len(rows), paging_complete=True,
                    partial=bool(skipped or warning or missing_specs), skipped_count=len(skipped),
                    skipped_positions=[item["position"] for item in skipped], skipped_listings=skipped,
                    skipped_specifications=missing_specs, skipped_specification_count=len(missing_specs),
                    warning=warning, note=NOTE)
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        code, message = 6, f"Cannot verify outdoor tool data: {exc}"
    return error_envelope(code, message, provenance(url, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(m["source_url"], doc["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], "category entries on one page.", m["note"])
        for label in ("listings", "specifications"):
            omitted = m["skipped_" + label]
            if omitted:
                names = ", ".join(f"{r['position']} ({r['name']})" for r in omitted)
                print("Partial. Skipped", len(omitted), label if len(omitted) > 1 else label[:-1], "•", names)
        if m["warning"]:
            print("Partial. Specifications unknown.", m["warning"])
        for r in doc["results"]:
            print(r["model"], r["title"], r["url"], sep=" | ")
            if r.get("package"):
                print(r["package"])
            if r.get("includes"):
                print("Includes", " • ".join(r["includes"]))
            for line in r.get("specifications") or []:
                print(" | ".join(x or "[blank]" for x in line))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
