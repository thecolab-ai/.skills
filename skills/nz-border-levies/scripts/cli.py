#!/usr/bin/env python3
"""Read published NZ Customs border processing levy tables."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from html import unescape
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "New Zealand Customs Service"
LICENCE = "Adapted from Crown copyright New Zealand Customs data under CC BY 4.0."
HOST = "www.customs.govt.nz"
BASE = "https://" + HOST
URL = BASE + "/travel-to-and-from-new-zealand/border-processing-levies"
HEADERS = ["How you travel", "Customs levy", "MPI biosecurity levy", "Total"]
TRAVEL = [f"{direction} by {mode}" for direction in ("Arriving", "Departing")
          for mode in ("air or private boat", "cruise ship")]
GST = "The rates shown below do not include Goods and Services Tax (GST)."
COLLECTION = ("For most travellers, the levies are included in the cost of an airline or cruise ticket. "
              "Travellers arriving on private aircraft or private boats are invoiced separately.")
REVIEW = ("Border processing levy rates are reviewed periodically to ensure they reflect forecast "
          "costs and traveller volumes.")
NOTES = ("These levy rates have been published in the New Zealand Gazette. "
         "For more information about the biosecurity levy, visit MPI’s website.")
HIDDEN = re.compile(r"<(?:del|s|strike|style|template|noscript)\b|line-through|\bhidden\b|"
                    r"display\s*:\s*none|visibility\s*:\s*collapse|opacity\s*:\s*0\b", re.I)


def require(ok):
    if not ok:
        raise ValueError("Unverified field")


def one(pattern, body):
    value, = re.findall(pattern, body, re.S)
    return value


def clean(fragment):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", fragment)).split())


def visible(fragment):
    return not HIDDEN.search(unescape(fragment)) and "\ufffd" not in fragment


def parse_row(row):
    require(visible(row) and not re.search(r"\b(?:rowspan|colspan)\b", row))
    cells = re.findall(r"<td\b[^>]*>.*?</td>", row, re.S)
    travel, customs, mpi, total = map(clean, cells)
    require(row.count("<td") == 4 and clean(row) == " ".join((travel, customs, mpi, total)))
    require(travel in TRAVEL and all(re.fullmatch(r"NZ\$(?:0|[1-9]\d*)\.\d{2}", v)
                                     for v in [customs, total] + ([] if mpi == "Nil" else [mpi])))
    require(Decimal(customs[3:]) + (0 if mpi == "Nil" else Decimal(mpi[3:])) == Decimal(total[3:]))
    return dict(travel=travel, customs=customs, mpi_biosecurity=mpi, total=total)


def table(section, period, skipped):
    header, body, tail = one(r"(.*?<tbody\b[^>]*>\s*<tr\b.*?</tr>)(.*?)(</tbody>\s*</table>.*)", section)
    require(visible(header + tail) and header.count("<table") == 1)
    require([clean(c) for c in re.findall(r"<th\b[^>]*>.*?</th>", header, re.S)] == HEADERS)
    require(clean(header) == " ".join(HEADERS) and "NZ$" not in tail)
    rows = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    require(len(rows) == body.count("<tr") == body.count("</tr>"))
    remaining = re.sub(r"<tr\b[^>]*>.*?</tr>", "", body, flags=re.S)
    require(visible(remaining))
    if clean(remaining):
        skipped.append(f"{period}, text outside rows")
    labels = [clean(m.group(1)) if (m := re.search(r"<td\b[^>]*>(.*?)</td>", row, re.S)) else ""
              for row in rows]
    counts = Counter(labels)
    result = []
    for i, (row, label) in enumerate(zip(rows, labels), 1):
        try:
            require(counts[label] == 1)
            result.append(dict(period=period, **parse_row(row)))
        except ValueError:
            skipped.append(f"{period}, row {i} ({label if label in TRAVEL else 'unknown'})")
    skipped.extend(f"{period}, missing {name}" for name in TRAVEL if name not in counts)
    return result


def parse(html, now):
    page = re.sub(r"<!--.*?-->|<(script|svg|style)\b.*?</\1>", "", html, flags=re.S | re.I)
    require(page.count("</html>") == 1 and not re.search(r"""rel\s*=\s*['"]?next""", page, re.I))
    heading = one(r"<h1\b[^>]*>.*?</h1>", page)
    require(visible(heading) and clean(heading) == "Border processing levies")
    field = one(r"<span\b[^>]*>Page updated: [^<>]+</span>", page)
    require(visible(field))
    updated = datetime.strptime(clean(field), "Page updated: %I.%M%p %d %B %Y").replace(tzinfo=NZ)
    require(updated <= now and updated.utcoffset() == updated.replace(fold=1).utcoffset())
    content = one(r'<div\b[^>]*id="main-content".*?(?=<h2>Performance reports</h2>)', page)
    intro, first, before, second, after = re.split(r"(<h2\b[^>]*>.*?</h2>)", content, flags=re.S)
    require(visible(intro + first + second) and clean(intro) == GST + " " + COLLECTION)
    require(page.count("<table") == page.count("</table>") == 2 and clean(before.split("</table>")[-1]) == REVIEW)
    require(visible(before.split("</table>")[-1]))
    tail = after.rsplit("</table>", 1)[-1]
    require(visible(tail) and clean(tail).replace(" .", ".") == NOTES)
    periods = [clean(first), clean(second)]
    end = datetime.strptime(periods[0], "Levy rates until %d %B %Y").date()
    start = datetime.strptime(periods[1], "Levy rates from %d %B %Y").date()
    require(start == end + timedelta(days=1))
    records, skipped = [], []
    for section, period in zip([before, after], periods):
        try:
            records.extend(table(section, period, skipped))
        except ValueError:
            skipped.append("Unverified table for " + period)
    require(records)
    warnings = ["Published schedules only. First start and second end dates, individual charges and exemptions unknown."]
    if (now - updated).days > 365:
        warnings.append("Page timestamp over one year old. Rates may be stale.")
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=updated.isoformat())
    meta.update(timezone="Pacific/Auckland", timezone_assumed=True, currency="NZD", gst=GST,
                collection=COLLECTION, review=REVIEW, warnings=warnings, periods=periods,
                total=len(re.findall(r"<tr\b[^>]*>\s*<td\b", content)), returned=len(records), skipped=skipped, skipped_count=len(skipped),
                partial=bool(skipped), paging_complete=True)
    return result_envelope(records, meta)


def lookup(args):
    meta = provenance(URL, OWNER, licence=LICENCE)
    if args not in ([], ["--json"]):
        return error_envelope(2, "Expected only optional --json", meta)
    try:
        return parse(nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18), datetime.now(NZ))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=exc.retry_after)
    except (ValueError, OverflowError):
        return error_envelope(6, "Unverified levy page, collection rules, dates or rates", meta)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args in (["-h"], ["--help"]):
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--json", action="store_true")
        parser.print_help()
        return 0
    data = lookup(args)
    m = data["meta"]
    if "--json" in args:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(URL, data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "updated", m["latest_data"], "(Pacific/Auckland assumed)", "retrieved", m["retrieved_at"])
        print(LICENCE, GST, COLLECTION, REVIEW, *m["warnings"], sep="\n")
        print(m["returned"], "of", m["total"], "source rows, one page, NZD")
        if m["partial"]:
            print("Partial. Unknown or skipped", ", ".join(m["skipped"]))
        print("Period", *HEADERS, sep=" | ")
        for row in data["results"]:
            print(*row.values(), sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
