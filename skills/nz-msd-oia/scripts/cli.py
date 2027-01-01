#!/usr/bin/env python3
"""Browse selected MSD Official Information Act response links by month."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

ROOT = "https://www.msd.govt.nz"
PREFIX = "/about-msd-and-our-work/publications-resources/official-information-responses/"
INDEX = ROOT + PREFIX + "responses-to-official-information-act-requests.html"
OWNER = "Ministry of Social Development"
NOTICE = "Selected archive only. Later responses may be missing. File links can repeat or cover parts of one response."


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


def one(pattern, text):
    matches = re.findall(pattern, text, re.S)
    if len(matches) != 1:
        raise ValueError("Unexpected MSD archive structure")
    return matches[0]


class LinkTargets(HTMLParser):
    """Keep a slot for each anchor, including missing or ambiguous destinations."""

    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            hrefs = [value for key, value in attrs if key == "href"]
            self.targets.append(hrefs[0] if len(hrefs) == 1 and hrefs[0] else "")


def listing(text):
    if "</html>" not in text or "\ufffd" in text:
        raise ValueError("Incomplete or corrupt archive page")
    modified = date.fromisoformat(one(r'<meta name="DC\.Date\.modified" content="([^"]+)"', text))
    content = one(r'<div id="content">(.*?)<!-- id="content" -->', text)
    title = clean(one(r"<h1>(.*?)</h1>", content))
    labels = re.findall(r'<div class="links (\w+)"><a\b[^>]*>(.*?)</a>', content, re.S)
    if not labels:
        raise ValueError("Missing MSD archive links")
    parser = LinkTargets()
    parser.feed(content)
    parser.close()
    if (len(labels) != len(parser.targets) or len(labels) != content.count('class="links ')
            or re.search(r"""\srel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=[\s"'/>])""", text, re.I)):
        raise ValueError("Empty, partial or changed MSD link listing")
    links = [(kind, href, label) for (kind, label), href in zip(labels, parser.targets)]
    return modified.isoformat(), title, links


def archive(text):
    modified, title, links = listing(text)
    if title.casefold() != "responses to oia requests":
        raise ValueError("Expected MSD OIA index")
    months = {}
    for kind, href, label in links:
        url = urlsplit(href)
        path = url.path
        if (kind not in ("default", "website") or url.netloc not in ("", "www.msd.govt.nz") or url.query
                or not path.startswith(PREFIX) or not re.fullmatch(r"\d{4}/[\w-]+\.html", path[len(PREFIX):])):
            raise ValueError("Unexpected month link")
        year = path[len(PREFIX):][:4]
        month = datetime.strptime(clean(label) + " " + year, "%B responses to OIA requests %Y")
        key = month.strftime("%Y-%m")
        if key in months or month.strftime("%B").lower() not in path.lower():
            raise ValueError("Duplicate or mismatched archive month")
        months[key] = ROOT + path
    return modified, months


def document(kind, path, label, month):
    decoded = unquote(path)
    ext = path.rsplit(".", 1)[-1].lower()
    if (not path.startswith("/documents" + PREFIX) or ".." in decoded.split("/")
            or "\\" in decoded or "?" in path or "#" in path
            or (kind, ext) not in {("pdf", "pdf"), ("excel", "xlsx"), ("excel", "xls"), ("excel", "xlsm")}):
        raise ValueError("Unexpected MSD document link")

    # Older lists omit the dash. Split out file metadata independently of the date.
    text = clean(label)
    details = re.fullmatch(r"(.+?) \(((?:PDF|Excel)\b[^()]*)\)", text, re.I)
    title, file_label = details.groups() if details else (text, None)
    if not title:
        raise ValueError("Missing document title")
    prefix = re.fullmatch(r"([0-9/]+)(?:\s*[-–]\s*|\s+)(.+)", title)
    raw, title = prefix.groups() if prefix else (None, title)
    released = None
    if raw:
        try:
            if re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", raw):
                released = datetime.strptime(raw, "%d/%m/%Y").date().isoformat()
            elif re.fullmatch(r"\d{8}", raw):
                released = datetime.strptime(raw, "%d%m%Y").date().isoformat()
        except ValueError:
            pass
    row = {"release_date": released, "title": title, "file_label": file_label,
           "format": ext, "url": ROOT + path}
    if not released:
        row.update(raw_date=raw, warning="Malformed or missing MSD date, release date unknown")
    elif not released.startswith(month):
        row.update(raw_date=raw, warning="Listed date conflicts with archive month, actual release date unknown")
    if not file_label:
        row["warning"] = (row.get("warning", "") + " Unrecognised file label").strip()
    return row


def documents(text, month):
    modified, title, links = listing(text)
    expected = datetime.strptime(month, "%Y-%m").strftime("%B %Y").lower()
    details = {"total_links": len(links)}
    # The index, URL and dated entries agree on this misspelt heading.
    if title.casefold() == "febraury 2018 responses to oia requests" and month == "2018-02":
        details["heading_warning"] = "MSD heading misspelt: " + title
    elif not re.search(rf"\b{expected}\b", title, re.I) or "oia" not in title.lower():
        raise ValueError("MSD returned a different archive month")
    rows, skipped = [], []
    for number, (kind, href, label) in enumerate(links, 1):
        try:
            rows.append(document(kind, href, label, month))
        except ValueError as exc:
            skipped.append({"link": number, "label": clean(label), "reason": str(exc)})
    if not rows:
        raise ValueError("No readable MSD document links")
    details.update(partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    return modified, rows, details


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.msd.govt.nz"}, timeout=15,
                                         max_bytes=1_000_000, expect_json=False)
    actual = urlsplit(final)
    if (actual.scheme != "https" or actual.netloc.lower() not in {"www.msd.govt.nz", "www.msd.govt.nz:443"}
            or actual.path.rstrip("/") != urlsplit(url).path or actual.query):
        raise ValueError("Redirect changed the requested MSD listing")
    return body.decode("utf-8")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--month", help="YYYY-MM, omit to list indexed months")
    parser.add_argument("--title", help="Case-insensitive title substring within a month")
    parser.add_argument("--json", action="store_true")
    url = INDEX
    try:
        args = parser.parse_args(argv)
        if args.title is not None and (not args.month or not plain(args.title)):
            raise InputError("Supply both --month and a non-empty --title")
        if args.month is not None and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", args.month):
            raise InputError("Use YYYY-MM for the month")
        updated, months = archive(fetch(INDEX))
        if args.month is None:
            rows = [{"month": key, "url": months[key]} for key in sorted(months, reverse=True)]
            modified, latest = updated, max(months)
        else:
            if args.month not in months:
                raise InputError(f"Month absent from index. Last listed month {max(months)}.")
            url = months[args.month]
            modified, rows, details = documents(fetch(url), args.month)
            latest = max((row["release_date"] for row in rows if (row["release_date"] or "").startswith(args.month)), default=None)
        info = provenance(url, OWNER, licence="CC BY 4.0 unless otherwise stated", latest_data=latest)
        info.update(index_url=INDEX, index_modified=updated, last_indexed_month=max(months), notice=NOTICE,
                    source_modified=modified, total_links=len(rows), paging_complete=True)
        if args.month:
            info.update(details)
            info["unique_files"] = len({r["url"] for r in rows})
        if args.title:
            rows = [r for r in rows if plain(args.title) in plain(r["title"])]
        info["matched"] = len(rows)
        if not rows and info.get("skipped"):
            return error_envelope(6, "No verified match after skipping unreadable links", info)
        if not rows:
            return error_envelope(2, "No listed title matches within that month", info)
        return result_envelope(rows, info)
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), provenance(url, OWNER))


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        info = result["meta"]
        print(f"{OWNER} | {info['source_url']} | retrieved {info['retrieved_at']}")
        print(f"{info['matched']} of {info['total_links']} links | last month indexed {info['last_indexed_month']}")
        print(info["notice"])
        if "heading_warning" in info:
            print(info["heading_warning"])
        if info.get("partial"):
            print(f"Partial result, skipped {info['skipped_count']} links")
            for item in info["skipped"]:
                print(f"Link {item['link']} | {item['label']} | {item['reason']}")
        for row in result["results"]:
            print(" | ".join(value or "unknown" for value in row.values()))
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
