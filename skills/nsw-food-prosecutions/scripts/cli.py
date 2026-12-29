#!/usr/bin/env python3
"""Read NSW Food Authority court prosecution register entries by trade name, council or decision."""
import unicodedata
import argparse
import html
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:["'](?:[^"'<>]*\s)?next(?=[\s"'])|next(?=[\s>]))""", re.I)

ROOT = "https://www.foodauthority.nsw.gov.au"
SOURCE = ROOT + "/offences/prosecutions"
OWNER = "NSW Food Authority"
CREDIT = ("Includes material © State of New South Wales through the NSW Food Authority, "
          "sourced from NSW Food Authority, www.foodauthority.nsw.gov.au.")
NOTE = ("Published court register only. Offence dates are verbatim, not publication dates. "
        "Check full decisions and parties at the linked entries. Ownership may change. "
        "Current compliance, register update date and historical coverage are unknown.")
HEADERS = ["Trade name and prosecution details", "Name of convicted", "Usual place of business",
           "Council area", "Date of offence", "Decision (click for definition)"]
KEYS = ["trade", "name", "place", "council", "offence", "desc"]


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


def council_key(value):
    # Both spellings occur on the same register.
    return re.sub(r"\bmid coast\b", "midcoast", plain(value))


def content(raw):
    raw = re.sub(r"<(?:br\s*/?|/p|/li)>", "\n", raw, flags=re.I)
    lines = html.unescape(re.sub(r"<[^>]*>", "", raw)).splitlines()
    return "\n".join(" ".join(line.split()) for line in lines if line.strip())


def entry(row, today):
    cells = re.findall(r'<td headers="view-field-prosecution-notice-([a-z]+)-table-column(?:--\d+)?"[^>]*>(.*?)</td>', row, re.S)
    if [key for key, value in cells] != KEYS or row.count("<td") != len(KEYS):
        raise ValueError("Unexpected register columns")
    trade, _, _, council, dates, decision = (content(value) for key, value in cells)
    path, = re.findall(r'<a href="(/offences/prosecutions/[a-zA-Z0-9_-]+)"', cells[0][1])
    if not all((council, dates, decision)) or "\ufffd" in trade + council + dates + decision:
        raise ValueError("Missing or unreadable entry")
    years = re.findall(r"(?<!\d)([12]\d{3})(?!\d)", dates)
    if not years or any(int(year) > today.year for year in years):
        raise ValueError("Missing or future offence year")
    for value in re.findall(r"(?<!\d)\d{4}-\d{1,2}-\d{1,2}(?!\d)", dates):
        if datetime.strptime(value, "%Y-%m-%d").date() > today:
            raise ValueError("Future offence date")
    return dict(trade_name=None if trade in ("", "N/A") else trade, council=council,
                offence_dates=dates, decision=decision, url=ROOT + path)


def parse(page, args, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", "", page, flags=re.I | re.S)
    if ("</html>" not in page or "<h1>Prosecutions</h1>" not in page or 'name="s" value=""' not in page
            or "view-id-prosecution_notices" not in page or page.count("<table") != 1
            or re.search(r'pager__|class="[^"]*pagination', page)
            or NEXT_LINK.search(page) or re.search(r"(?:\?|&(?:amp;)?)page=\d", page, re.I)):
        raise ValueError("Incomplete, filtered or paginated register")
    table, = re.findall(r'<table class="cols-6">(.*?)</table>', page, re.S)
    if [content(h) for h in re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)] != HEADERS:
        raise ValueError("Unexpected register headings")
    body, = re.findall(r"<tbody>(.*?)</tbody>", table, re.S)
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if (len(rows) != body.count("<tr") or len(rows) != body.count("</tr>")
            or (not rows and (body.strip() or re.search(
                r"unavailable|unable to load|failed to load|access denied|/offences/prosecutions/|<td\b", page, re.I)))):
        raise ValueError("Missing or truncated register rows")
    links = Counter(re.findall(r'<a href="(/offences/prosecutions/[a-zA-Z0-9_-]+)"', body))
    verified, skipped = [], []
    for pos, raw in enumerate(rows, 1):
        try:
            record = entry(raw, today)
            if links[record["url"].removeprefix(ROOT)] > 1:
                raise ValueError("Duplicate prosecution link")
            verified.append(record)
        except ValueError as exc:
            trade = re.search(r'<td headers="view-field-prosecution-notice-trade-table-column(?:--\d+)?"[^>]*>(.*?)</td>',
                              raw, re.S)
            label = content(trade[1]) if trade and not re.search(r"<t[dh]\b", trade[1], re.I) else ""
            skipped.append(dict(position=pos, trade_name=label if label not in ("", "N/A") else None,
                                reason=str(exc)))
    council = council_key(args.council)
    candidates = [r for r in verified if (args.council in plain(r["council"]) or council in council_key(r["council"]))
                  and args.decision in plain(r["decision"])]
    unknown = sum(r["trade_name"] is None for r in candidates)
    matches = [r for r in candidates if args.trade in plain(r["trade_name"] or "")]
    meta = provenance(SOURCE, OWNER, licence=CREDIT)
    meta.update(total=len(rows), returned=len(matches), paging_complete=True, warning=NOTE,
                unknown_trade_names_before_filter=unknown, partial=bool(skipped or (args.trade and unknown)),
                skipped_count=len(skipped), skipped=skipped)
    if not rows:
        meta["warning"] += " No prosecutions listed. Compliance status unknown."
        return result_envelope([], meta)
    if not verified:
        return error_envelope(6, "No verified prosecution records", meta)
    if not matches:
        return error_envelope(6 if skipped else 2, "No verified match in the published register. " + NOTE, meta)
    return result_envelope(matches, meta)


def fetch_text(url, **options):
    body, _, final = nzfetch.fetch_bytes(url, expect_json=False, **options)
    if not final or final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source page")
    return body.decode("utf-8", "replace")


def query(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--trade", help="trade name substring")
    parser.add_argument("--council", help="council area substring")
    parser.add_argument("--decision", help="substring of the published decision wording")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        for key in ("trade", "council", "decision"):
            value = getattr(args, key)
            if value is not None and not plain(value):
                raise InputError("Supply non-blank search text")
            setattr(args, key, plain(value or ""))
        page = fetch_text(SOURCE, timeout=16, max_bytes=1500000, allowed_hosts={"www.foodauthority.nsw.gov.au"})
        return parse(page, args, datetime.now(ZoneInfo("Australia/Sydney")).date())
    except InputError as exc:
        return error_envelope(2, str(exc), provenance(SOURCE, OWNER))
    except ZoneInfoNotFoundError:
        return error_envelope(3, "Missing Australia/Sydney time zone", provenance(SOURCE, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"network error: {exc}. Try an Australian connection.", provenance(SOURCE, OWNER),
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify NSW prosecution register: {exc}", provenance(SOURCE, OWNER))


def main(argv):
    data = query(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    else:
        if meta.get("partial"):
            print("Partial results | unknown trade names before trade filter", meta["unknown_trade_names_before_filter"],
                  "| skipped", meta["skipped_count"], meta["skipped"], file=sys.stderr)
        if "error" in data:
            print(data["error"]["message"], file=sys.stderr)
        else:
            print(OWNER, "| {returned} of {total} register rows".format(**meta))
            if not meta["partial"] and meta["unknown_trade_names_before_filter"]:
                print("Unknown trade names", meta["unknown_trade_names_before_filter"])
            print(meta["warning"])
            for row in data["results"]:
                print(row["trade_name"] or "Trade name unknown", row["council"], row["url"], sep=" | ")
                print("Offence dates", row["offence_dates"], "Decision", row["decision"], sep="\n")
            print(SOURCE, "retrieved", meta["retrieved_at"], CREDIT)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
