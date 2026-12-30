#!/usr/bin/env python3
"""Read NT Building Practitioners Board public search and registration pages."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qs, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

ROOT = "https://www.ntlis.nt.gov.au/building-practitioners/"
OWNER = "Northern Territory Building Practitioners Board"
LICENCE = "Northern Territory Government copyright. Limited fair dealing exceptions."
OPTS = dict(allowed_hosts={"www.ntlis.nt.gov.au"}, timeout=20, max_bytes=1500000)
WARNING = ("Possible matches only. The Board gives no record update date or completeness guarantee. "
           "Keep the published status and all periods including future ones. Check the original for scope, "
           "conditions and related registrations. Identity and authority to perform specific work are unknown.")
STATES = {"ACTIVE", "EXPIRED", "CANCELLED", "SUSPENDED", "INACTIVE"}
FIELDS = ["Name of Individual or Company", "Registration Number", "Category", "Scope of Works", "Status",
          "Independent Review Engineer", "Postal Address", "Telephone Number", "Mobile Number",
          "Active Registration Periods", "Conditions or Endorsements", "Related Company or Individual"]


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def check_url(requested, final):
    # Compare decoded parameters, including blank filters and repeated values.
    def identity(url):
        parts = urlsplit(url)
        path = unquote(parts.path, errors="strict").removesuffix("/")
        return (parts.scheme, parts.netloc.lower(), path,
                parse_qs(parts.query, keep_blank_values=True, errors="strict"))

    if identity(requested) != identity(final):
        raise ValueError("Source changed the requested page or search")


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **OPTS)
    check_url(url, final)
    return raw.decode("utf-8")


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def search_name(value):
    # The register distinguishes O'Connor from OConnor. Keep internal
    # punctuation and normalise its typography before the public GET.
    value = re.sub("[`´ʻʼ‘’‛′]", "'", value)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(c for c in value if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    value = re.sub("[‐‑‒–—―−]", "-", value)
    return " ".join(value.strip().strip("\"'“”").split())


def table(page, style):
    if ("</html>" not in page or "\ufffd" in page or page.count("<table") != 1
            or re.search(r"""rel=['"]next|[?&]page=\d""", page, re.I)):
        raise ValueError("Incomplete or paged register")
    body, = re.findall(fr'<table class="{style}">(.*?)</table>', page, re.S)
    blocks = re.findall(r"<tr>(.*?)</tr>", body, re.S)
    if not blocks or len(blocks) != body.count("<tr") or len(blocks) != body.count("</tr>"):
        raise ValueError("Missing or repeated table boundaries")
    return blocks


def matches(page):
    page = re.sub(r"<!--.*?-->|<script\b.*?</script>", "", page, flags=re.I | re.S)
    count, = re.findall(r"Records Found: (\d+)</p>", page)
    header, *blocks = table(page, "table_ochre")
    if (re.findall(r"<th>(.*?)</th>", header) != ["Name", "Contact Number", "Address", "Category", "Status"]
            or len(blocks) != int(count) or page.count('href="result.jsp?') > len(blocks)):
        raise ValueError("Incomplete or changed results")
    if not blocks and ("<h1>Search Results</h1>" not in page
            or re.search(r"unavailable|unable to load|maintenance|pagination|error|offline|failed|try again", clean(page), re.I)
            or not re.search(r'<p>Records Found: 0</p>\s*<table class="table_ochre">.*?</thead>'
                             r'\s*<tbody>\s*</tbody>\s*</table>', page, re.S)):
        raise ValueError("Unverified empty Board results")
    if len(blocks) > 50:
        raise Invalid(f"{count} possible matches. Narrow your search to at most 50.")
    rows, skipped, seen = [], [], set()
    for i, block in enumerate(blocks, 1):
        cells = re.findall(r"<td>(.*?)</td>", block, re.S)
        first = cells[0] if cells else ""
        ids = re.findall(r'href="result\.jsp\?id=(\d{1,12})"', block)
        for record in ids:
            if record in seen:
                raise ValueError("Duplicate Board IDs")
            seen.add(record)
        # A missing cell boundary can merge a name with contact details.
        anchor = re.fullmatch(r'\s*<a\b([^>]*)>(.*?)</a>\s*', first, re.S)
        name = ""
        linked = False
        if anchor and not re.search(r"</?(?:td|a)\b", anchor[2], re.I):
            linked = len(ids) == 1 and f'href="result.jsp?id={ids[0]}"' in anchor[1]
            if linked or (len(cells) == 5 and "href" not in anchor[1]):
                name = clean(anchor[2])
        if (len(cells) != 5 or block.count("<td") != 5 or block.count("</td>") != 5
                or not linked or not name
                or not clean(cells[3]) or clean(cells[4]) not in STATES):
            label = f"record {ids[0]}" if ids else f"row {i}"
            skipped.append(f"{name} ({label})" if name else label)
            continue
        record, = ids
        rows.append(dict(name=name, record=record, category=clean(cells[3]),
                         board_status=clean(cells[4]), url=ROOT + "result.jsp?id=" + record))
    if skipped and not rows:
        raise ValueError("No readable Board records")
    return rows, skipped


def detail(page, row, expected, today):
    page = re.sub(r"<!--.*?(?:-->|\Z)", "", page, flags=re.S)
    values = {}
    for block in table(page, "table_info"):
        key, = re.findall(r"<th\b[^>]*>(.*?)</th>", block, re.S)
        value, = re.findall(r"<td>(.*?)</td>", block, re.S)
        if key in values:
            raise ValueError("Repeated detail field")
        values[key] = clean(value)
    if list(values) != FIELDS:
        raise ValueError("Changed registration fields")
    number = values["Registration Number"]
    names = {row["name"]}
    # A surname-first search hit can appear in given-name order on the detail page.
    personal = re.fullmatch(r"([^,]+), ([^,]+)", row["name"])
    if personal:
        names.add(f"{personal[2]} {personal[1]}")
    if (values[FIELDS[0]] not in names or values["Category"] != row["category"]
            or values["Status"] != row["board_status"] or not re.fullmatch(r"[0-9]{1,10}[A-Z]{2}", number)
            or expected and number != expected):
        raise ValueError("Record and search details disagree")
    raw = values["Active Registration Periods"]
    pairs = re.findall(r"(\d{2}/\d{2}/\d{4}) - (\d{2}/\d{2}/\d{4})", raw)
    if not pairs or " ".join(f"{a} - {b}" for a, b in pairs) != raw:
        raise ValueError("Incomplete active registration periods")
    periods = []
    for a, b in pairs:
        start, end = [datetime.strptime(s, "%d/%m/%Y").date() for s in (a, b)]
        if end < start:
            raise ValueError("Reversed registration dates")
        periods.append(dict(start=start.isoformat(), end=end.isoformat()))
    if row["board_status"] == "ACTIVE" and not any(p["start"] <= today.isoformat() <= p["end"] for p in periods):
        raise ValueError("Board ACTIVE label outside published dates. Current status unknown.")
    return dict(row, registration=number, active_periods=periods,
                scope_of_works=values["Scope of Works"] or None,
                conditions_or_endorsements=values["Conditions or Endorsements"] or None,
                independent_review_engineer=values["Independent Review Engineer"] or None)


def run(argv, today=None):
    url = ROOT + "index.jsp"
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--name", help="Company or surname fragment, 3 to 100 characters")
    group.add_argument("--registration", help="Full number including the two-letter category suffix")
    parser.add_argument("--record", help="Select a record ID returned by the same name search")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.name is not None:
            term = search_name(args.name)
            if not 3 <= len(term) <= 100 or not any(c.isalpha() for c in term) or not term.isprintable():
                raise Invalid("Use 3–100 printable characters including a letter")
            if args.record is not None and not re.fullmatch(r"[0-9]{1,12}", args.record):
                raise Invalid("Use a numeric record ID returned by the search")
            params = {"name": term}
        else:
            args.registration = re.sub(r"(?<=[0-9])\s*[-‐‑‒–—―−]?\s*(?=[A-Z]{2}$)", "",
                                       args.registration.strip().upper())
            if args.record is not None or not re.fullmatch("[0-9]{1,10}[A-Z]{2}", args.registration):
                raise Invalid("Use a registration number including the two-letter suffix, without --record")
            params = {"reg": args.registration}
        # Explicit empty status includes expired records as well as active registrations.
        warning = WARNING
        url = search = ROOT + "results.jsp?" + urlencode(dict(params, status=""))
        hits, skipped = matches(fetch_page(url))
        if not hits and args.name is not None and "-" in term:
            spaced = " ".join(term.replace("-", " ").split())
            if len(spaced) >= 3:
                # Only widen after a verified zero. Preserve genuine hyphenated surnames.
                url = search = ROOT + "results.jsp?" + urlencode(dict(name=spaced, status=""))
                hits, skipped = matches(fetch_page(url))
                warning += " The hyphenated search returned zero. Retried with spaces."
        if skipped:
            warning += f" Skipped {len(skipped)} invalid records ({', '.join(skipped)})."
        rows = hits
        if args.record or (hits and args.registration):
            selected = [r for r in hits if not args.record or r["record"] == args.record]
            if skipped and (args.registration or not selected):
                raise ValueError("Cannot verify requested record. " + warning)
            if len(selected) != 1:
                raise Invalid("No unique matching record. Check the full number or use --name with --record.")
            row, = selected
            url = row["url"]
            rows = [detail(fetch_page(url), row, args.registration,
                           today or datetime.now(ZoneInfo("Australia/Darwin")).date())]
        meta = provenance(url, OWNER, licence=LICENCE)
        meta.update(search_url=search, search_matches=len(hits) + len(skipped), total=len(rows), returned=len(rows),
                    skipped=len(skipped), skipped_rows=skipped, paging_finished=True,
                    latest_data=None, warning=warning, time_zone="Australia/Darwin")
        if not hits:
            meta["warning"] = "No Board matches listed. Registration unknown. " + warning
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, problem = 2, str(exc)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              provenance(url, OWNER, licence=LICENCE), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        code, problem = 6, f"Cannot verify Board register. {exc}"
    return error_envelope(code, problem, provenance(url, OWNER, licence=LICENCE))


def main(argv):
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(OWNER, LICENCE, meta["source_url"], "retrieved", meta["retrieved_at"])
        print("{returned} shown | {search_matches} search matches | Australia/Darwin".format(**meta))
        print(meta["warning"])
        for row in data["results"]:
            print(" | ".join(f"{k}={v if v is not None else 'unknown'}" for k, v in row.items()))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
