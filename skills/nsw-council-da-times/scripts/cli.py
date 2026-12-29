#!/usr/bin/env python3
"""Read NSW council league table snapshots for DA lodgement and assessment days."""
import unicodedata
import argparse
import html
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.planning.nsw.gov.au"
URL = (f"https://{HOST}/the-planning-system/housing/faster-assessments-program/"
       "council-league-table")
OWNER = "NSW Department of Planning, Housing and Infrastructure"
NOTICE = ("Snapshot averages in days. Gross assessment time includes waits for applicant information. "
          "The month identifies a snapshot, not an application cohort. Missing values are unknown. "
          "RSDA referral is for regionally significant development applications. "
          "These figures do not predict individual processing times.")
HEADERS = ["Council", "Average lodgement days", "Average assessment days", "Details"]
REFERRAL = "average_rsda_assessment_referral_days"
UNVERIFIED = object()  # Distinguish broken Details panels from published blanks.


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def arguments(argv):
    p = Parser(description=__doc__, allow_abbrev=False)
    p.add_argument("--council", help="part of council name")
    p.add_argument("--month", help="snapshot YYYY-MM (default latest on page)")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    if args.council is not None and not plain(args.council):
        p.error("empty council name")
    if args.month is not None and not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[012])", args.month):
        p.error("expected YYYY-MM")
    return args


def days(text):
    if not text:
        return None
    if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", text):
        raise ValueError("unexpected day value")
    return int(text.replace(",", ""))


def referral_days(row, details, name, lodged, assessed):
    links = re.findall(r'js-open-dialog-([0-9]+-cl--dialog-[0-9]+)', row)
    if not links and "<button" not in row:
        return None
    link, = links
    panel = details[link]
    fields = [html.unescape(v).strip() for v in re.findall(r"<p>([^<]*)</p>", panel)]
    if (len(fields) != 8 or fields[::2] != HEADERS[:3] + ["Average RSDA assessment referral days"]
            or fields[1:6:2] != [name, lodged, assessed]):
        raise ValueError("unverified referral panel")
    return days(fields[-1])


def read_table(table, body):
    headings = re.findall(r"<th\b[^>]*>(.*?)</th>", table, re.S)
    if headings != HEADERS or "</tbody>" not in table:
        raise ValueError("changed council table headings or body")
    tbody, = re.findall(r"<tbody\b[^>]*>(.*?)</tbody>", table, re.S)
    records = re.findall(r'<tr\b([^>]*)>(.*?)</tr>', tbody, re.S)
    if not records or len(records) + 1 != table.count("<tr"):
        raise ValueError("incomplete council rows")
    details = {}
    pattern = r'role="dialog"[^>]*\sid="([0-9]+-cl--dialog-[0-9]+)"[^>]*>.*?<table>(.*?)</table>'
    for link, panel in re.findall(pattern, body, re.S):
        details[link] = panel if link not in details else ""
    rows = {}
    for index, (attrs, row) in enumerate(records, 1):
        label = re.search(r'data-loop-index="([^"]+)"', attrs)
        name = html.unescape(label[1]).strip() if label else ""
        cells = [html.unescape(v).strip() for v in re.findall(r"<td>([^<]*)</td>", row)]
        key = name or (cells and cells[0]) or f"row {index}"
        try:
            if (not name or name in rows or len(cells) != 3 or cells[0] != name
                    or row.count("<td") != 4 or row.count("</td>") != 4):
                raise ValueError("missing or repeated council")
            _, lodged, assessed = cells
            summary = dict(council=name, average_lodgement_days=days(lodged),
                           average_assessment_days=days(assessed))
        except ValueError:
            rows[key] = None
            continue
        try:
            summary[REFERRAL] = referral_days(row, details, name, lodged, assessed)
        except (ValueError, KeyError):
            summary[REFERRAL] = UNVERIFIED
        rows[name] = summary
    return rows


def snapshots(page, today):
    blocks = re.split(r"The following\s*<strong>([A-Za-z]+) snapshot is as of "
                      r"([0-9]{1,2} [A-Za-z]+ [0-9]{4})</strong>", page)[1:]
    count = page.count("snapshot is as of")
    if ("</html>" not in page or "\ufffd" in page or not count or len(blocks) != 3 * count
            or count != page.count('<table class="tab-data-table"')):
        raise ValueError("missing snapshot dates or tables")
    result = {}
    # The page renders the same snapshots twice. Never silently pick one.
    seen = []
    for label, stamp, body in zip(blocks[::3], blocks[1::3], blocks[2::3]):
        table, = re.findall(r'<table class="tab-data-table".*?</table>', body, re.S)
        captured = datetime.strptime(stamp, "%d %B %Y").date()
        previous = captured.replace(day=1) - timedelta(days=1)
        if previous.strftime("%B") != label or captured > today:
            raise ValueError("unexpected snapshot date")
        month = previous.strftime("%Y-%m")
        rows = read_table(table, body)
        if month in result:
            date, first = result[month]
            if date != captured:
                raise ValueError("conflicting snapshot dates")
            # Withhold contradictory records, including rows missing from one copy.
            for name in sorted(first.keys() | rows.keys()):
                a, b = first.get(name), rows.get(name)
                if not a or not b or any(a[k] != b[k] for k in a if k != REFERRAL):
                    rows[name] = None
                elif a[REFERRAL] != b[REFERRAL]:
                    b[REFERRAL] = UNVERIFIED
        result[month] = captured, rows
        seen.append(month)
    if seen != list(result) * 2:
        raise ValueError("incomplete monthly tables")
    councils = {name for _, rows in result.values() for name, row in rows.items() if row is not None}
    for _, rows in result.values():
        for name in sorted(councils - rows.keys()):
            rows[name] = None
        if not any(rows.values()):
            raise ValueError("no verifiable council rows")
    return result


def lookup(args):
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=20, max_bytes=15000000)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    page = raw.decode("utf-8", "replace")
    today = datetime.now(ZoneInfo("Australia/Sydney")).date()
    data = snapshots(page, today)
    month = args.month or max(data)
    if month not in data:
        raise InvalidInput("available snapshot months: " + ", ".join(sorted(data)))
    captured, rows = data[month]
    query = plain(args.council)
    names = [name for name in rows if query in plain(name)]
    if not names:
        # Only relax a formal council name when it resolves to an exact label.
        short = re.sub(r"^city of | (?:city |shire |regional )?council$", "", query)
        names = [name for name in rows if short and plain(name) == short]
    skipped = [name for name in rows if rows[name] is None]
    matches = [rows[name] for name in names if rows[name] is not None]
    unverified = []
    for row in matches:
        if row[REFERRAL] is UNVERIFIED:
            unverified.append(row["council"])
            row[REFERRAL] = None
    if not matches and skipped:
        raise ValueError("incomplete snapshot, skipped councils: " + ", ".join(skipped))
    if not matches:
        raise InvalidInput("unknown council, omit --council to list published names")
    meta = provenance(URL, OWNER, licence="CC BY 4.0 with exceptions", latest_data=captured.isoformat())
    meta.update(snapshot_month=month, available_months=sorted(data), total_count=len(matches),
                council_count=len(rows), paging_finished=True, warning=NOTICE,
                skipped_count=len(skipped), skipped=skipped, unverified_referrals=unverified,
                attribution=f"© State of New South Wales and Department of Planning, Housing and Infrastructure {captured.year}")
    if skipped:
        meta["warning"] += f" Skipped {len(skipped)} unverifiable councils: " + ", ".join(skipped) + "."
    if unverified:
        meta["warning"] += " Could not verify RSDA referral days for " + ", ".join(unverified) + "."
    if (today - captured).days > 60:
        meta["warning"] += " Snapshot over 60 days old."
    return matches, meta


def display(rows, meta):
    print(meta["attribution"], URL)
    print(f"Snapshot {meta['snapshot_month']} as of {meta['latest_data']} | retrieved {meta['retrieved_at']}")
    print("Available months", ", ".join(meta["available_months"]))
    print(meta["warning"])
    print(f"{len(rows)} matches out of {meta['council_count']} councils")
    for row in rows:
        values = [str(x) if x is not None else "unknown" for x in row.values()]
        print(f"{values[0]} | lodgement {values[1]}"
              f" | assessment {values[2]} | RSDA assessment referral {values[3]}")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    machine = "--json" in argv
    try:
        args = arguments(argv)
        rows, meta = lookup(args)
    except (InvalidInput, nzfetch.FetchError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = 6
        if isinstance(exc, InvalidInput):
            code = 2
        elif isinstance(exc, nzfetch.Blocked):
            code = 4
        elif isinstance(exc, nzfetch.FetchError) and not isinstance(exc, nzfetch.UnexpectedReply):
            code = 5
        prefix = {4: "network error: blocked: ", 5: "network error: ", 6: "invalid snapshot data: "}
        message = prefix.get(code, "") + str(exc)
        if machine:
            print(json.dumps(error_envelope(code, message, provenance(URL, OWNER),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(f"Error: {message}", file=sys.stderr)
        return code
    if machine:
        print(json.dumps(result_envelope(rows, meta)))
    else:
        display(rows, meta)
    return 0


if __name__ == "__main__":
    sys.exit(main())
