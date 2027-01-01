#!/usr/bin/env python3
"""Read the first public MCNZ results for a practitioner name."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

ROOT = "https://www.mcnz.org.nz"
PATH = "/registration/registers-of-doctors-and-physician-associates/"
REGISTER = ROOT + PATH
OWNER = "Medical Council of New Zealand"
NOTICE = "Search results only. Identity, conditions and scope are unverified. Check the linked public record."


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def field(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated Medical Council field")
    return values[0]


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def display(text):
    value = " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())
    if not value or "�" in value or re.search(r"<(?:del|s|strike)\b|line-through", text, re.I):
        raise ValueError("Missing or damaged practitioner field")
    return value


def calendar_date(value):
    return datetime.strptime(value, "%d %B %Y").date()


def practitioner(tile):
    path, name = field(r'<a href="([^"]+)" class="b-search-register-tile__title-link">(.*?)</a>', tile)
    if not re.fullmatch(PATH + r"doctor/[\w%-]+/", path):
        raise ValueError("Unexpected practitioner URL")
    tag, label = field(r'<span class="b-tag b-tag--(doctor|associate)">(.*?)</span>', tile)
    role = display(label)
    if role != {"doctor": "Doctor", "associate": "Physician Associate"}[tag]:
        raise ValueError("Unexpected practitioner type")
    row = {"name": display(name), "profession": role, "url": ROOT + path}
    for key in ("location", "speciality", "status"):
        row[key] = display(field(r'<li class="b-doctor-detail__list-item b-doctor-detail__content-'
                               + key + r'(?:\s[^"]*)?">(.*?)</li>', tile))
    match = re.fullmatch(r"(Practising|Not [Pp]ractising|Inactive|Suspended)(?: \(certificate expires (.+)\))?", row["status"])
    if not match:
        raise ValueError("Unrecognised practising status. Check the register directly.")
    row["status"] = match[1]
    row["certificate_expires"] = calendar_date(match[2]).isoformat() if match[2] else None
    return row


def parse(body, keyword, today, info):
    body = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", body, flags=re.S | re.I)
    if body.count("</html>") != 1:
        raise ValueError("Incomplete or corrupt Medical Council page")
    echo = field(r'<input [^>]*value="([^"]*)" name="keyword"', body)
    if html.unescape(echo) != keyword:
        raise ValueError("Register did not apply this query")
    summary = field(r'<div id="search-results-summary"[^>]*>(.*?)</div>', body)
    more = re.search(r"b-pagination__loadbutton|[?&](?:amp;)?(?:page|start)=\d|"
                     r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b""", body, re.I)
    if 'class="b-results-message__message__title">No results</h3>' in body:
        panel = field(r'<ul id="search-results-wrap"[^>]*>(.*?)</ul>\s*<div id="search-results-pager-wrap"[^>]*>\s*</div>', body)
        message = " ".join(html.unescape(re.sub("<[^>]+>", " ", panel)).split())
        expected = f"No results Sorry we couldn't find anything matching “{keyword}”. Try using a different search term."
        if summary.strip() or message != expected or "b-search-register-tile" in body or more or "�" in body:
            raise ValueError("Inconsistent empty register search")
        info.update(total=0, returned=0, latest_data=None, paging_complete=True, partial=False, skipped=[], skipped_count=0,
                    notice="No practitioners listed. Registration unknown. " + NOTICE)
        return result_envelope([], info)
    match = field(r'<span class="b-search-result__match-name">(.*?)</span>', summary)
    if html.unescape(match) != f"“{keyword}”":
        raise ValueError("Register summary does not match this query")
    total = int(field(r"<h3>(\d+) practitioners?\s+found matching ", summary))
    updated = calendar_date(field(r"Registers last updated ([^<]+)</span>", summary))
    info["latest_data"] = updated.isoformat()
    if updated > today:
        raise ValueError("Register update is in the future")
    panel = field(r'<ul id="search-results-wrap"[^>]*>(.*?)</ul>\s*<div id="search-results-pager-wrap"', body)
    marker = '<li class="b-search-register-tile '
    cards = panel.split(marker)[1:]
    partial = total > 20
    if not partial and more:
        raise ValueError("Unexpected additional register pages")
    if (not cards or len(cards) != body.count(marker) or len(cards) != min(total, 20)
            or partial != ("b-pagination__loadbutton" in body)
            or "�" in body.replace(panel, "")):
        raise ValueError("Incomplete Medical Council results or changed paging")
    if partial:
        button = field(r'<a\b[^>]*\bb-pagination__loadbutton\b[^>]*>', body)
        href = re.search(r"""\shref\s*=\s*(["'])(.*?)\1""", button, re.I)
        if href:
            target = urlsplit(urljoin(REGISTER, html.unescape(href[2])))
            params = parse_qs(target.query, keep_blank_values=True, errors="strict")
            if (target.scheme != "https" or target.netloc.lower() not in ("www.mcnz.org.nz", "www.mcnz.org.nz:443")
                    or target.path.rstrip("/") != PATH.rstrip("/")
                    or params != {"keyword": [keyword], "start": [str(len(cards) + 1)]}):
                raise ValueError("Inconsistent register continuation")
    rows, skipped = [], []
    for index, tile in enumerate(cards, 1):
        try:
            rows.append(practitioner(tile))
        except ValueError:
            name = re.search(r'class="b-search-register-tile__title-link">(.*?)</a>', tile, re.S)
            label = " ".join(html.unescape(re.sub(r"<[^>]*>", "", name[1])).split()) if name else ""
            skipped.append(label or f"entry {index}")
    info.update(skipped=skipped, skipped_count=len(skipped), partial=partial or bool(skipped))
    if not rows:
        raise ValueError(f"No verifiable register entries. Skipped {len(skipped)}: " + ", ".join(skipped))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Duplicate practitioner URL")
    info.update(total=total, returned=len(rows), paging_complete=not partial,
                notice=("Partial first page. Refine the name. " if partial else "") + NOTICE)
    if skipped:
        info["notice"] += f" Skipped {len(skipped)}: " + ", ".join(skipped)
    if any(plain(keyword) not in plain(row["name"]) for row in rows):
        info["notice"] += " Some displayed names do not contain the search text in that order. Council matches can be approximate."
    if (today - updated).days > 7:
        info["notice"] += " Register update over seven days old. Current status unknown."
    return result_envelope(rows, info)


def run(argv):
    info = provenance(REGISTER, OWNER)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="Practitioner name or name fragment")
    parser.add_argument("--json", action="store_true")
    try:
        keyword = parser.parse_args(argv).name.strip()
        if not keyword.isprintable() or not any(c.isalpha() for c in keyword):
            raise InputError("Supply a practitioner name or name fragment")
        url = REGISTER + "?" + urlencode({"keyword": keyword})
        info["source_url"] = url
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.mcnz.org.nz"}, max_bytes=500_000, timeout=12)
        target = urlsplit(final)
        params = parse_qs(target.query, keep_blank_values=True, errors="strict")
        if (target.scheme != "https" or target.netloc.lower() not in ("www.mcnz.org.nz", "www.mcnz.org.nz:443")
                or target.path.removesuffix("/") != PATH.removesuffix("/") or params != {"keyword": [keyword]}):
            raise ValueError("Unexpected register redirect or changed search")
        body = raw.decode("utf-8")
        info = provenance(url, OWNER)
        return parse(body, keyword, nztime.now().date(), info)
    except InputError as exc:
        return error_envelope(2, str(exc), info)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              info, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), info)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{OWNER} | updated {info['latest_data'] or 'unknown'} | retrieved {info['retrieved_at']}")
        print(info["source_url"])
        print(f"{info['returned']} of {info['total']} | {info['notice']}")
        for row in data["results"]:
            print(f"{row['name']} | {row['profession']} | {row['location']} | {row['speciality']}")
            print(f"  {row['status']} | certificate expiry {row['certificate_expires'] or 'unknown'}")
            print(" ", row["url"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
