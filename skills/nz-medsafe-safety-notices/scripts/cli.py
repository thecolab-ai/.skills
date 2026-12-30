#!/usr/bin/env python3
"""Read the Medsafe NZ recent safety communications index."""
import unicodedata
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ

URL = "https://www.medsafe.govt.nz/Safety/SafetyCommunications.asp"
ARCHIVE = urljoin(URL, "AlertsArchive.asp")
RIGHTS = "Crown copyright. Credit Medsafe. Written permission required for commercial use."
NOTE = ("Recent index only. Dates refer to communications and can include updates to the same page. "
        "Check linked notices for details and later changes. No current safety or monitoring status inferred. "
        "A missing entry does not establish safety.")


def endpoint(url):
    parts = urlsplit(url)
    path = tuple(unquote(segment) for segment in parts.path.removesuffix("/").split("/"))
    return parts.scheme, parts.hostname, parts.port or 443, path, parts.query


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, **options)
    if endpoint(final) != endpoint(url):
        raise ValueError("Redirect changed the requested URL")
    return body.decode("utf-8", "replace")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class CheckPaging(HTMLParser):
    def handle_starttag(self, tag, attrs):
        if tag in ("a", "link"):
            for name, value in attrs:
                value = (value or "").casefold()
                if ((name == "rel" and "next" in value.split())
                        or (name == "href" and re.search(r"[?&](?:page(?:number)?|offset|start)=|/page/\d+\b", value))):
                    raise ValueError("Unexpected pagination")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def date(value):
    if not re.fullmatch(r"\d{1,2} [A-Za-z]+ \d{4}", value):
        raise ValueError("Unexpected date")
    return datetime.strptime(value, "%d %B %Y").date()


def communication(raw, revised):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
    if (len(cells) != 4 or raw.count("<td") != 4 or raw.count("</td>") != 4
            or raw.count("</tr>") != 1 or "\ufffd" in raw
            or re.search(r"<(?:s|strike|del|template|script|style)\b|rowspan|colspan", raw, re.I)
            or re.search(r"<[^>]*?(?:\bhidden\b|display\s*:\s*none|visibility\s*:\s*collapse|line-through)", raw, re.I)):
        raise ValueError
    when, kind, product, topic = map(clean, cells)
    published = date(when)
    if published > revised or kind not in ("Alert", "Monitoring") or not product or not topic:
        raise ValueError
    (href, title), = re.findall(r'<a href="([^"]+)">(.*?)</a>', cells[-1], re.S)
    if topic != clean(title) or not re.fullmatch(r"(?:Alerts/(?:[\w.-]|%20)+|\.\./hot/RecallActionNoticesNew/\d+)\.asp", href):
        raise ValueError
    logo = re.search(r"""<img\b[^>]*\salt\s*=\s*["']M² logo["']""", html.unescape(cells[-1]), re.I)
    return dict(date=published.isoformat(), communication=kind, product_type=product,
                topic=topic, url=urljoin(URL, href), m2_logo=bool(logo))


def parse(page, today):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "</html>" not in page:
        raise ValueError("Incomplete index")
    paging = CheckPaging()
    paging.feed(page)
    paging.close()
    revision, = re.findall(r'<p class="updated">Revised: ([^<]+)</p>', page)
    revised = date(clean(revision))
    if revised > today:
        raise ValueError("Future revision date")
    table, = re.finditer(r'<h3 id="recent">Recent safety communications</h3>\s*<table>(.*?)</table>', page, re.S)
    block = table[1]
    boundary = '<h3 id="archive"><a href="AlertsArchive.asp">'
    gap, archive, _ = page[table.end():].partition(boundary)
    if not archive or re.search(r"<(?:table|tr|td)\b|load\s+more|pagination", gap, re.I):
        raise ValueError("Unverified archive boundary")
    head, body = block.split("</thead>")
    columns = [clean(v) for v in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    if columns != ["Date", "Communication", "Product Type", "Topic"]:
        raise ValueError("Changed safety communication columns")
    body = body.strip()
    wrapper = re.fullmatch(r'<tbody(?: class="[^"]*")?>(.*?)</tbody>', body, re.S)
    if wrapper:
        body = wrapper[1].strip()
    if re.search(r"</?tbody\b", body, re.I):
        raise ValueError("Incomplete or unexpected notice group")
    outside = page[:table.start()] + page[table.end():] if body else page
    outage = (r"\b(?:unavailable|unable to load|try again|failed to load|service error|server error)\b"
              r"|\b(?:under|scheduled|planned|site|system|website)\s+maintenance\b"
              r"|(?:^|>)\s*maintenance\s*(?:<|$)")
    if re.search(outage, outside, re.I) or (not body and re.search(r"\bmaintenance\b", page, re.I)):
        raise ValueError("Recent index unavailable")
    prefix, *blocks = re.split(r"(?=<tr\b)", body)
    if prefix or body.count("</tr>") > len(blocks):
        raise ValueError("Missing or incomplete rows")
    rows, skipped = [], []
    for pos, raw in enumerate(blocks, 1):
        if raw.partition("</tr>")[2].strip():
            raise ValueError("Unexpected content between notices")
        try:
            rows.append(communication(raw, revised))
        except ValueError:
            title = re.search(r"<a\b[^>]*>(.*?)</a>", raw, re.S)
            label = clean(title[1] if title else raw)[:110]
            skipped.append(f"Index row {pos} ({label or 'no topic'})")
    return revised, rows, skipped


def metadata(latest=None):
    return provenance(URL, "Medsafe", licence=RIGHTS, latest_data=latest)


def matches(row, term):
    topic, product = plain(row["topic"]), plain(row["product_type"])
    if term in topic or term in product:
        return True
    # Allow intervening words, but never match just part of a lot or model
    # number when combining separate keywords.
    words = re.findall(r"\w+", term)
    return len(words) > 1 and set(words).issubset(re.findall(r"\w+", topic + " " + product))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--find", action="append", default=[],
                        help="substring or all whole words in one topic and product type")
    parser.add_argument("--kind", action="append", default=[], choices=("alert", "monitoring"), type=plain)
    parser.add_argument("--json", action="store_true")
    meta = metadata()
    try:
        args = parser.parse_args(argv)
        if len(args.find) > 1 or len(args.kind) > 1:
            raise Invalid("Use --find and --kind at most once each")
        term = plain(args.find[0]) if args.find else ""
        if args.find and not term:
            raise Invalid("Enter a topic or product type, or omit --find")
        page = fetch_text(URL, allowed_hosts={"www.medsafe.govt.nz"}, max_bytes=600000, timeout=20)
        today = datetime.now(NZ).date()
        revised, rows, skipped = parse(page, today)
        selected = [r for r in rows if (not args.kind or args.kind[0] == r["communication"].lower())
                    and matches(r, term)]
        meta = metadata(revised.isoformat())
        meta.update(index_revised=revised.isoformat(), index_age_days=(today - revised).days,
                    timezone="Pacific/Auckland", archive=ARCHIVE, note=NOTE, total=len(rows) + len(skipped),
                    returned=len(selected), partial=bool(skipped), skipped_count=len(skipped),
                    skipped=skipped, paging_complete=True)
        if not rows and not skipped:
            meta["note"] += " None listed. Check Medsafe for other notices. Safety unknown."
        elif not selected:
            if skipped:
                return error_envelope(6, "No verified match in incomplete safety index", meta)
            raise Invalid("No matching recent communication. Archive and notice bodies excluded")
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"network error: {exc}", meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify Medsafe safety communications: {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, file=sys.stderr)
        if m.get("partial"):
            print("Skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    else:
        print("Medsafe", URL, "retrieved", m["retrieved_at"])
        print("Index revised", m["index_revised"], "NZ time,", m["index_age_days"], "days ago")
        print(RIGHTS, m["note"], "Archive", ARCHIVE)
        print(m["returned"], "of", m["total"], "entries on one page")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print("{date} | {communication} | {product_type} | {topic} | {url}".format(**row)
                  + (" | M² logo" if row["m2_logo"] else ""))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
