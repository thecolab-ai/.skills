#!/usr/bin/env python3
"""Read one NZ Companies Office disqualified director search page."""
import argparse
import html
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

SEARCH = "https://app.companiesoffice.govt.nz/companies/app/ui/pages/individual/search"
OWNER = "New Zealand Companies Office (MBIE)"
LICENCE = "Crown copyright, CC BY 4.0 unless otherwise stated"
CAUTION = ("Name matches only. Identity and eligibility unknown. Check the original listing, "
           "including any comments. Some prohibitions and current bankruptcies are absent.")
SIZE = 25


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def search_name(name):
    """Use register-compatible punctuation while retaining macrons and internal apostrophes."""
    name = " ".join(unicodedata.normalize("NFC", name).split())
    if name.startswith(("‘", "’")) and name.endswith(("‘", "’")):
        name = name[1:-1].strip()
    name = re.sub("[\u2010-\u2015\u2212]", "-", name)
    name = re.sub("[`\u00b4\u02bb\u02bc\u2018-\u201b\u2032\uff07]", "'", name)
    name = re.sub('[“”„‟]', "", name)
    name = "".join(c for c in name if unicodedata.category(c) != "Cf")
    return " ".join(name.split())


def request_key(url):
    """Allow a canonical slash and equivalent query encoding or ordering."""
    parts = urlsplit(url)
    query = parse_qsl(parts.query, keep_blank_values=True, errors="strict")
    return (parts.scheme, parts.netloc.lower().removesuffix(":443"),
            parts.path.removesuffix("/"), sorted(query))


def one(pattern, body):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated Companies Office field")
    return " ".join(html.unescape(values[0]).split())


def generated_at(body, now):
    stamp = one(r"Generated on ([^<]+)<", body)
    fmt = "%A, %d %B %Y %H:%M:%S"
    try:
        local = datetime.strptime(stamp.rsplit(" ", 1)[0], fmt)
    except ValueError:
        raise ValueError("Invalid register generation time") from None
    for fold in (0, 1):
        instant = local.replace(tzinfo=NZ, fold=fold)
        if instant.strftime(fmt + " %Z") == stamp and -300 <= now.timestamp() - instant.timestamp():
            return instant.isoformat()
    raise ValueError("Future or unrecognised register generation time")


def record(row, position):
    if row.count('class="indResult"') != 1 or one(r'</h5>\s*<span[^>]*>([^<]*)</span>', row) != "(Disqualified)":
        raise ValueError("Unexpected director listing type")
    name = one(r"<h5[^>]*>([^<]*)</h5>", row)
    criterion = one(r"<dt>Disqualified criteria:</dt>\s*<dd>([^<]*)</dd>", row)
    if not name:
        raise ValueError("Missing listed name")
    dates = []
    for label in ("Start", "End"):
        value = one(r"<dt>" + label + r" date:</dt>\s*<dd>([^<]*)</dd>", row)
        try:
            dates.append(datetime.strptime(value, "%d %b %Y").date().isoformat())
        except ValueError:
            raise ValueError("Missing or unrecognised listing date") from None
    if dates[1] < dates[0]:
        raise ValueError("Inconsistent listing dates")
    return dict(position=position, listed_name=name, disqualified_criteria=criterion or None,
                start_date=dates[0], end_date=dates[1], aliases_listed="<dt>Aliases:</dt>" in row,
                comment_listed="<dt>Comment:</dt>" in row)


class ResultMarkers(HTMLParser):
    """Detect conflicting listings or navigation even if attribute quoting changes."""

    def __init__(self):
        super().__init__()
        self.empty_messages = 0
        self.has_results = False

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            tokens = (value or "").split()
            if key == "class":
                self.empty_messages += tokens.count("noResultMessage1")
                # The empty page also has a div with class "panelTabs results".
                if ({"current", "indResult"}.intersection(tokens) or tokens == ["results"]
                        or (tag == "table" and "results" in tokens)):
                    self.has_results = True
            elif key == "rel" and "next" in (value or "").lower().split():
                self.has_results = True


def parse(body, query, page, now):
    if "</html>" not in body or "\ufffd" in body:
        raise ValueError("Incomplete or corrupt register page")
    body = re.sub(r"<!--.*?-->|<script\b[^>]*>.*?</script>", "", body, flags=re.I | re.S)
    echo = one(r'name="q" id="indQ" value="([^"]*)"', body)
    if echo != query or not re.search(r'<option value="DDIR"\s+selected="selected">Disqualified</option>', body):
        raise ValueError("Register did not confirm the requested name and disqualified role")
    generated = generated_at(body, now)
    markers = ResultMarkers()
    markers.feed(body)
    markers.close()
    if markers.empty_messages:
        empty = (r'<div class="noResultMessageIcon">\s*'
                 r'<div class="noResultMessage1">Your search returned no results\.</div>\s*'
                 r'<div class="noResultMessage2">We couldn\'t find results for your exact search\.</div>')
        if (page != 1 or markers.empty_messages != 1 or markers.has_results or not re.search(empty, body)
                or re.search(r'<h4\b[^>]*>\s*Displaying', body, re.I)):
            raise ValueError("Inconsistent empty register page")
        return [], 0, generated, []
    ranges = re.findall(r"<h4>Displaying (\d+) - (\d+) of ([\d,]+) results?\.", body)
    if len(ranges) != 1:
        raise ValueError("Missing register count")
    first, last, total = (int(value.replace(",", "")) for value in ranges[0])
    offset = (page - 1) * SIZE
    if offset >= total:
        raise InputError("Page beyond the displayed total")
    current = re.findall(r'<span class="current">(\d+)</span>', body)
    if (first != offset + 1 or last != min(offset + SIZE, total)
            or current != ([str(page)] * 2 if total > SIZE else [])):
        raise ValueError("Unexpected register page or range")
    tables = re.findall(r'<table class="results">.*?<tbody>(.*?)</tbody>', body, re.S)
    if len(tables) != 1:
        raise ValueError("Missing or repeated results table")
    table = tables[0]
    rows = re.findall(r"<tr>(.*?)</tr>", table, re.S)
    if len(rows) != last - first + 1 or len(rows) != len(re.findall(r"<tr\b", table)):
        raise ValueError("Incomplete disqualified director listings")
    listings, skipped = [], []
    for position, row in enumerate(rows, first):
        try:
            listings.append(record(row, position))
        except ValueError:
            # Use only the register position to identify an unverified listing.
            skipped.append(position)
    if not listings:
        raise ValueError("No readable disqualified director listings")
    return listings, total, generated, skipped


def run(argv):
    meta = provenance(SEARCH, OWNER, licence=LICENCE)
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("name", help="Name search, including possible matches on aliases")
    parser.add_argument("--page", type=int, default=1, help="One page of 25, starting at 1")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        query = search_name(args.name)
        if not (1 <= len(query) <= 182 and any(c.isalpha() for c in query) and query.isprintable()):
            raise InputError("Enter a director name up to 182 characters")
        if not 1 <= args.page <= 10000:
            raise InputError("Page must be between 1 and 10000")
        params = dict(q=query, roleType="DDIR", indEntityTypes="ALL", indDirStatus="ALL",
                      indEntityStatusGroups="ALL", indShrStatus="ALL", advancedPanel="false",
                      mode="standard", expandedResults="")
        if args.page > 1:
            params.update(start=(args.page - 1) * SIZE, limit=SIZE)
        url = SEARCH + "?" + urlencode(params)
        meta["source_url"] = url
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"app.companiesoffice.govt.nz"},
                                            max_bytes=800_000, timeout=15)
        if request_key(final) != request_key(url):
            raise ValueError("Unexpected redirect, cannot verify requested data")
        body = raw.decode("utf-8")
        meta = provenance(url, OWNER, licence=LICENCE)
        now = datetime.now(timezone.utc)
        rows, total, generated, skipped = parse(body, query, args.page, now)
        meta.update(report_generated_at=generated, register_update_date="unknown", page=args.page,
                    returned=len(rows), total=total, paging_complete=total <= SIZE and not skipped,
                    next_page=args.page + 1 if args.page * SIZE < total else None, caution=CAUTION)
        if not rows:
            meta["caution"] = "No matching listings returned. " + CAUTION
        if query != args.name:
            meta["caution"] += f" Searched as {query}."
        if skipped:
            meta.update(partial=True, skipped_count=len(skipped), skipped=skipped)
            meta["caution"] += f" Skipped {len(skipped)} unreadable listings at positions {', '.join(map(str, skipped))}."
        if now.timestamp() - datetime.fromisoformat(generated).timestamp() > 3600:
            meta["caution"] += " Report generated over an hour ago. Current status unknown."
        return result_envelope(rows, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, str(exc), meta)


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        info = data["meta"]
        print(f"{OWNER} | generated {info['report_generated_at']} | update date unknown")
        print(f"Retrieved {info['retrieved_at']} | {info['source_url']}")
        coverage = "complete page set" if info["paging_complete"] else "partial"
        print(f"Page {info['page']} | {info['returned']} of {info['total']} | {coverage}")
        print(info["caution"])
        for row in data["results"]:
            print(f"{row['position']}. {row['listed_name']} | {row['disqualified_criteria'] or 'criteria unknown'} | "
                  f"{row['start_date']} to {row['end_date']} | aliases listed {row['aliases_listed']} | "
                  f"comment listed {row['comment_listed']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
