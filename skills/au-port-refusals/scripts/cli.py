#!/usr/bin/env python3
"""Search AMSA port refusal directions by ship name or IMO."""
import unicodedata
import argparse
from datetime import datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html

HOST = "www.amsa.gov.au"
URL = "https://www.amsa.gov.au/vessels-operators/port-state-control/refusal-access-list-and-letters-warning-list"
OWNER = "Australian Maritime Safety Authority"
LICENCE = "© Australian Maritime Safety Authority 2020. CC BY 4.0 for covered material"
NOTE = ("Published directions include historical entries. Changes since the page date unknown. "
        "No determination of current port access.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def lines(cell):
    return [text for part in re.split(r"</p>|<br><br>|</h4>", cell) if (text := clean(part))]


def date(text):
    return datetime.strptime(text, "%d %B %Y").date()


class ReleaseLinks(HTMLParser):
    """Match the release label to an anchor with one unambiguous href."""

    def __init__(self, label):
        super().__init__()
        self.label = label
        self.links = []
        self.url = None
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            hrefs = [v for k, v in attrs if k == "href"]
            self.url = hrefs[0] if len(hrefs) == 1 else None
            self.text = []

    def handle_data(self, data):
        if self.url:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "a":
            if (" ".join(" ".join(self.text).split()) == self.label
                    and re.fullmatch(r"https://media\.amsa\.gov\.au/media-release/[\w-]+", self.url or "")):
                self.links.append(self.url)
            self.url = None


def direction(heading, body, updated):
    match = re.fullmatch(r"(.+) \(IMO ([0-9]{7}) ?\) - Issue date: (.+)", heading)
    if not match:
        raise ValueError("Invalid heading")
    name, imo, issued = match.groups()
    issued = date(issued)
    period, table = body.split("<table")
    if table.count("</table>") != 1 or not table.endswith("</table>"):
        raise ValueError("Incomplete direction table")
    label_cell, value_cell = re.findall(r"<td\b[^>]*>(.*?)</td>", table, re.S)
    labels, values = lines(label_cell), lines(value_cell)
    if (labels[0] != "Particulars of ship" or labels[1] not in ("Name", "Present name")
            or labels[2] != "IMO no." or values[:2] != [name, imo] or issued > updated):
        raise ValueError("Unverified ship identity or date")
    fields = dict(zip(labels[1:], values, strict=True))
    reason, = [v for k, v in fields.items() if k in (
        "Reason for issuing refusal of access direction", "Reason for issuing refusal of access")]
    expiry = date(fields["Expiry date"])
    if (expiry < issued or len(fields) != len(values)
            or not re.match(r"Refused access for [0-9]+ (days?|months?|years?)\b", clean(period))):
        raise ValueError("Invalid period or fields")
    # Older directions include the company number inside the ISM company text.
    ism = fields.get("ISM Company")
    company_number = fields.get("IMO Company Number")
    if company_number and not re.fullmatch(r"[0-9]{7}", company_number):
        company_number = None
    if ism and not company_number:
        match = re.search(r"\bIMO(?: Company Number)? ([0-9]{7})\)?$", ism)
        if match:
            company_number = match[1]
    release = fields.get("Media release (details of direction issued)")
    parser = ReleaseLinks(release)
    if release:
        parser.feed(value_cell)
        parser.close()
    links = parser.links
    return dict(name=name, imo=imo, issued=issued.isoformat(), expiry=expiry.isoformat(),
                period=clean(period), flag=fields["Flag"], reason=None if reason == "-" else reason,
                operator=fields.get("Operator"), ism_company=ism, imo_company_number=company_number,
                media_release=release, media_release_url=links[0] if len(links) == 1 else None)


def parse(page, today):
    page = visible_html(page)
    if "</html>" not in page or "\ufffd" in page or re.search(r"""\brel\s*=\s*['"]?next\b|pager__item""", page, re.I):
        raise ValueError("Incomplete directions page")
    stamp, = re.findall(r'<div class="[^"]*lastupdated[^"]*">Last updated: ([^<]+)</div>', page)
    updated = date(stamp)
    section, = re.findall(r"<h2>Refusal of access</h2>(.*?)<h2>Operators issued with a letter of warning</h2>",
                          page, re.S)
    section = section.replace("&nbsp;", " ")
    groups = re.findall(r'<h3 id="(iss[^"]+)">(Issued [^<]+)</h3>', section)
    if (updated > today or not groups or groups != re.findall(r'<a href="#(iss[^"]+)">(Issued [^<]+)</a>', section)
            or any("<dl " not in group for group in section.split("</h3>")[1:])):
        raise ValueError("Invalid update date or missing issue groups")
    blocks = re.findall(r'<dl class="ckeditor-accordion"><dt>(.*?)</dt><dd>(.*?)</dd></dl>', section, re.S)
    if (not blocks or any(section.count(tag) != len(blocks) for tag in ("<dl", "<dt", "<dd"))
            or section.count("<table") != sum(body.count("<table") for _, body in blocks)):
        raise ValueError("Changed direction layout")
    rows, skipped = [], []
    for title, body in blocks:
        heading = clean(title)
        try:
            rows.append(direction(heading, body, updated))
        except (ValueError, KeyError, IndexError):
            skipped.append(heading or "Unnamed direction")
    if not rows:
        raise ValueError("No verifiable directions")
    return updated.isoformat(), rows, skipped


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=1_000_000,
                                         expect_json=False)
    if not isinstance(final, str) or final.split("#", 1)[0].removesuffix("/") != url:
        raise ValueError("Redirect changed the requested page")
    return body.decode("utf-8", "replace")


def lookup(args):
    term = plain(args.name)
    if args.name is not None and not term:
        raise InputError("Supply a ship name")
    imo = None
    if args.imo is not None:
        match = re.fullmatch(r"(?:IMO\s*)?([0-9]{7})", args.imo.strip(), re.I)
        if not match:
            raise InputError("Supply a seven-digit IMO number")
        imo = match[1]
    page = fetch_text(URL)
    updated, rows, skipped = parse(page, datetime.now(ZoneInfo("Australia/Sydney")).date())
    matches = [r for r in rows if term in plain(r["name"]) and (not imo or imo == r["imo"])]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated)
    meta.update(total_directions=len(rows) + len(skipped), returned=len(matches),
                paging_complete=True, partial=bool(skipped), skipped=skipped, skipped_count=len(skipped),
                warning=NOTE)
    if not matches:
        if skipped:
            return error_envelope(6, "No verified match in partial results. Port access unknown.", meta)
        return error_envelope(2, "No matching direction. Port access unknown.", meta)
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--name", help="ship name substring")
    parser.add_argument("--imo", help="seven digits with optional IMO prefix")
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, ZoneInfoNotFoundError):
            code = 3
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify port refusal directions: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if meta.get("partial"):
            print(f"Partial results, {meta['skipped_count']} skipped", *meta["skipped"], sep=" | ", file=sys.stderr)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(f"{OWNER} | {URL} | updated {meta['latest_data']} | retrieved {meta['retrieved_at']}")
            print(f"{meta['returned']} of {meta['total_directions']} directions on one page. {meta['warning']}")
            print(LICENCE)
            for row in data["results"]:
                print(row["name"], "IMO " + row["imo"], row["flag"], sep=" | ")
                print(f"Issued {row['issued']} | {row['period']} | Expiry {row['expiry']}")
                print("Reason", row["reason"] or "unknown", sep=" | ")
                if row["operator"]:
                    print("Operator", row["operator"], sep=" | ")
                if row["ism_company"]:
                    print("ISM Company", row["ism_company"], sep=" | ")
                if row["imo_company_number"] and row["imo_company_number"] not in (row["ism_company"] or ""):
                    print("IMO Company Number", row["imo_company_number"], sep=" | ")
                if row["media_release"]:
                    print(row["media_release"], row["media_release_url"] or "link unknown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
