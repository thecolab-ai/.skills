#!/usr/bin/env python3
"""Read incident notices or water health bulletins published by Environment Canterbury."""
import unicodedata
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

URLS = {"incidents": "https://www.ecan.govt.nz/your-region/your-environment/complying-with-the-resource-management-act/current-environmental-incidents",
        "river": "https://www.ecan.govt.nz/your-region/your-environment/water/health-warnings/river-warnings",
        "lake": "https://www.ecan.govt.nz/your-region/your-environment/water/health-warnings/lake-warnings"}
OWNER = "Environment Canterbury"
RIGHTS = "© Environment Canterbury. Personal, informational and non-commercial use only."
NOTE = ("Current status and safety unknown. Listings can be stale. Page edit dates may predate notices. "
        "Times as printed in NZ context (Pacific/Auckland). Missing years unknown.")
HEADINGS = {"incidents": "View current environmental incidents",
            "river": "River health warnings", "lake": "Lake health warnings"}
TEMP = "Temporary health warnings"
PERM = "Permanent health warnings"
ELEMENT = '<div class="element pikselin__elemental__blocks__'
ROW = '<div class="row listpage-item">'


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


def fold(text):
    return plain(text.replace("/", " "))


def bulletin(row, url):
    match = re.fullmatch(
        r'\s*<div class="listpage-item__content col-sm-12">\s*<h3>(.*?)</h3>\s*'
        r'(?:<div class="listpage-item__subtitle">(.*?)</div>\s*)?'
        r'<div class="listpage-item__text">(.*?)</div>\s*</div>\s*</div>\s*', row, re.S)
    if not match or "\ufffd" in row or row.count("<div") != 2 + (match[2] is not None) or row.count("<h3") != 1:
        raise ValueError("Changed listing format")
    title, subtitle, body = match.groups()
    body = body.replace('<a title="&lt;/a"></a>', "")  # Empty CMS anchor before a river link
    anchors = re.findall(r'<a\b[^>]*?\shref="([^"]+)"[^>]*>(.*?)</a>', body, re.S)
    links = [urljoin(url, html.unescape(href)) for href, _ in anchors]
    if (not clean(title) or not clean(body) or body.count("<a ") != len(links) or body.count("</a>") != len(links)
            or any(link == url or urlsplit(link).scheme not in ("https", "http")
                   or not urlsplit(link).hostname or re.search(r"[\s<>]", link) for link in links)
            or any(body.count("<" + tag + ">") != body.count("</" + tag + ">") for tag in ("p", "li"))):
        raise ValueError("Incomplete bulletin or link")
    return dict(title=clean(title), subtitle=clean(subtitle or "") or None, text=clean(body), links=links,
                link_labels=[clean(label) for _, label in anchors])


def has_pager(page, url):
    if re.search(r"""\brel\s*=\s*['"][^'"]*\bnext\b|\bclass\s*=\s*['"][^'"]*pagin""", page, re.I):
        return True
    for href in re.findall(r"""\bhref\s*=\s*['"]([^'"]+)['"]""", page, re.I):
        href = html.unescape(href)
        if not re.search(r"[?&](?:page|start|offset)=\d+", href, re.I):
            continue
        # Unrelated document downloads also use a start parameter.
        if re.search(r"[?&]page=\d+", href, re.I) or urljoin(url, href).split("?")[0].rstrip("/") == url:
            return True
    return False


def parse(page, topic):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.I | re.S)
    if (page.count("</html>") != 1 or f"<h1>{HEADINGS[topic]}</h1>" not in page
            or has_pager(page, URLS[topic])):
        raise ValueError("Incomplete, paged or unexpected notice page")
    stamp, = re.findall(r'Last updated:</strong>\s*<time datetime="([^"]+)">', page)
    edited = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date().isoformat()
    section, = re.findall(r'<section class="content-area">(.*?)</section>', page, re.S)
    before, *blocks = section.split(ELEMENT)
    if before.strip() or section.count("<div") != section.count("</div>"):
        raise ValueError("Changed content layout")
    groups = []
    skipped = []
    empty_lists = set()
    damaged_chars = 0
    for block in blocks:
        kind, body = block.split(">", 1)
        if kind.startswith('elementalecancalltoaction"') and "listpage-item" not in body:
            continue
        if kind.startswith('elementalecancontent"') and groups and groups[-1]["heading"] in empty_lists:
            notice = clean(body)
            if (groups[-1]["heading"] != TEMP or groups[-1]["notice"] is not None
                    or notice != "There are no temporary health warnings at this time."
                    or not re.fullmatch(r'\s*<div class="content-element__content">\s*<p>'
                                        + re.escape(notice) + r'</p>\s*</div>\s*</div>\s*', body)):
                raise ValueError("Unrecognised empty notice")
            groups[-1]["notice"] = notice
            continue
        if not kind.startswith('elementecanlist"'):
            raise ValueError("Unexpected notice block")
        header, *rows = body.split(ROW)
        heading = clean(header) or HEADINGS[topic]
        entries = []
        if not rows:
            if not re.fullmatch(
                    r'\s*(?:<h2 class="element__title">[^<]+</h2>\s*)?(?:<div>\s*</div>\s*)?</div>\s*', body):
                raise ValueError("Unrecognised list contents")
            empty_lists.add(heading)
        else:
            rows[-1], = re.findall(r"^(.*)</div>\s*</div>\s*\Z", rows[-1], re.S)
            for position, row in enumerate(rows, 1):
                if row.count("listpage-item__content") > 1:
                    raise ValueError("Ambiguous bulletin boundaries")
                try:
                    entries.append(bulletin(row, URLS[topic]))
                except ValueError as exc:
                    damaged_chars += row.count("\ufffd")
                    title = re.search(r"<h3>(.*?)</h3>", row, re.S)
                    name = clean(title[1]) if title else "untitled"
                    skipped.append(f"{heading} #{position} {name or 'untitled'} ({exc})")
        groups.append(dict(heading=heading, entries=entries, notice=None))
    expected = {"incidents": [HEADINGS[topic]], "river": [TEMP], "lake": [TEMP, PERM]}
    if ([g["heading"] for g in groups] != expected[topic]
            or any(g["heading"] in empty_lists and not g["notice"] for g in groups)
            or page.count("\ufffd") != damaged_chars
            or section.count("listpage-item__content") > section.count(ROW)):
        raise ValueError("Missing or incomplete notice section")
    return edited, groups, skipped


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    requested, received = urlsplit(url), urlsplit(final)
    if (received.scheme != requested.scheme or received.hostname != requested.hostname
            or received.port not in (None, 443) or received.query
            or unquote(received.path).rstrip("/") != requested.path.rstrip("/")):
        raise ValueError("Redirect changed the requested council page")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=URLS)
    parser.add_argument("--find", help="title, subtitle or text substring, or temporary/permanent section")
    parser.add_argument("--json", action="store_true")
    url = URLS["incidents"]
    try:
        args = parser.parse_args(argv)
        url = URLS[args.topic]
        literal = plain(args.find)
        term = fold(args.find or "")
        if args.find is not None and not literal:
            raise InputError("Supply a nonblank search phrase")
        page = fetch_text(url, allowed_hosts={"www.ecan.govt.nz"}, timeout=15, max_bytes=1_000_000)
        edited, groups, skipped = parse(page, args.topic)
        total = len(skipped) + sum(len(g["entries"]) for g in groups)
        missing = [b["title"] for group in groups for b in group["entries"] if not b["subtitle"]]
        section = next((g for g in groups if g["heading"] in (TEMP, PERM)
                        and term in (fold(g["heading"]), fold(g["heading"].split()[0]))), None)
        # A section name may also occur in another section's bulletin text.
        for group in groups:
            if group is not section:
                group["entries"] = [b for b in group["entries"] if any(
                    literal in plain(b[field]) or (term and term in fold(b[field] or ""))
                    for field in ("title", "subtitle", "text"))]
        matched = sum(len(g["entries"]) for g in groups)
        meta = provenance(url, OWNER, licence=RIGHTS, latest_data=edited)
        meta.update(total=total, matched=matched, paging_complete=True, scope=HEADINGS[args.topic],
                    note=NOTE, date_basis="Council page edit only")
        warnings = []
        if skipped:
            warnings.append(f"Skipped {len(skipped)} bulletins: " + ", ".join(skipped))
            meta.update(skipped=skipped, skipped_count=len(skipped))
        if missing:
            warnings.append(f"Unknown subtitles ({len(missing)}): " + ", ".join(missing))
        if warnings:
            meta.update(partial=True, warning=". ".join(warnings))
        if not total or (section and section["notice"] and not matched):
            notices = [g["heading"] + ": " + g["notice"] for g in groups if g["notice"]]
            if not total:
                notices.insert(0, "No bulletins listed.")
            meta["note"] = " ".join([*notices, NOTE])
            return result_envelope([], meta)
        if not matched:
            if skipped:
                raise ValueError("No verified match. " + meta["warning"])
            raise InputError("No matching published bulletin. Conditions and safety unknown.")
        return result_envelope([g for g in groups if g["entries"] or g["notice"]], meta)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify environmental notices: {exc}", provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{RIGHTS}\n{meta['scope']} · {meta['matched']} of {meta['total']} bulletins on one page · {meta['note']}")
        if meta.get("warning"):
            print(meta["warning"])
        for group in data["results"]:
            print(group["heading"])
            if group["notice"]:
                print(group["notice"])
            for b in group["entries"]:
                print(f"{b['title']} · {b['subtitle'] or 'Subtitle unknown'}\n{b['text']}")
                for label, link in zip(b["link_labels"], b["links"]):
                    print(label, link)
        print(f"{meta['source_url']} · Page edit {meta['latest_data']} · retrieved {meta['retrieved_at']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
