#!/usr/bin/env python3
"""Read the last published salary column in NZ ECE Funding Handbook Appendix 4."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.education.govt.nz"
URL = f"https://{HOST}/education-professionals/early-learning/funding-and-financials/ece-funding-handbook/appendix-4"
OWNER = "Ministry of Education"
LICENCE = "© Ministry of Education, CC BY-NC 4.0 with exclusions. Filtered and reformatted."
SCALES = {
    "base": ("Base salary scale (Step 1)", 1, []),
    "parity": ("Parity salary scale (Step 1-6)", 6, []),
    "extended": ("Extended parity salary scale (Partial Step 1-11+ Partial management step)", 11, ["K2, K3, K4"]),
    "full": ("Full parity salary scale (Full Step 1-11+ Full management steps)", 11, ["K2", "K3", "K4"]),
}
NOTE = ("Dated funding handbook rates only. May be outdated. Annual salaries use a 40-hour week. "
        "Hourly rates are indicative. Service scale, placement and entitlement unknown. "
        "Check sections 3-B-2 and 9-6 for special conditions.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def rates(table, steps, management):
    head, body = table.split("<tbody>")
    labels = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    prefix = ["Step"] if management else ["Step", "Qualification Group Notations"]
    if (len(labels) != len(prefix) + 4 or labels[:len(prefix)] != prefix or "</tbody>" not in body
            or labels[-3::2] != ["Indicative hourly rate*"] * 2):
        raise ValueError("Unexpected salary or hourly rate headings")
    dates = [datetime.strptime(label, "Salary from %d %B %Y").date() for label in labels[-4::2]]
    if dates[0] >= dates[1]:
        raise ValueError("Unordered salary dates")
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", body, re.S)
    if len(records) != len(steps) or body.count("<tr") != len(records) or body.count("</tr>") != len(records):
        raise ValueError("Incomplete salary scale")
    rows = []
    for step, row in zip(steps, records):
        fields = [clean(x) for x in re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.S)]
        if len(fields) != len(labels) or row.count("<td") != len(fields) or fields[0] != step:
            raise ValueError("Missing or shifted step")
        salary, hourly = fields[-2:]
        if not re.fullmatch(r"\$\d{1,3},\d{3}", salary) or not re.fullmatch(r"\$\d+\.\d\d", hourly):
            raise ValueError("Missing or changed rate")
        rows.append(dict(role="management" if management else "certificated teacher", step=step,
                         qualification_notations=None if management else fields[1] or None,
                         salary_from=dates[-1].isoformat(), annual_nzd=int(salary[1:].replace(",", "")),
                         indicative_hourly_nzd=hourly[1:]))
    return rows


def parse(page, scale):
    if ("</html>" not in page or "40-hour employed week" not in page
            or "Minimum salary scales from 1 November 2023" not in page):
        raise ValueError("Incomplete appendix or changed salary basis")
    stamp, = re.findall(r"Date published:(.*?)</span>", page, re.S)
    published = datetime.strptime(clean(stamp), "%d %B %Y").date()
    if published > datetime.now(NZ).date():
        raise ValueError("Future publication date")
    title, count, managers = SCALES[scale]
    blocks = re.findall(r"<h3\b[^>]*>(.*?)</h3>(.*?)(?=<h[23]\b|</html>)", page, re.S)
    section, = [block for label, block in blocks if clean(label).rstrip(" #") == title]
    expected = ["Minimum salary scale for certificated teachers"]
    if managers:
        expected.append("Minimum salary scale for management positions")
    headings = [clean(x) for x in re.findall(r"<h4\b[^>]*>(.*?)</h4>", section, re.S)]
    tables = re.findall(r"<table\b[^>]*>(.*?)</table>", section, re.S)
    if (headings != expected or len(tables) != len(expected) or section.count("<table") != len(tables)
            or section.count("</table>") != len(tables)):
        raise ValueError("Unexpected teacher or management tables")
    rows = rates(tables[0], [str(i) for i in range(1, count + 1)], False)
    if managers:
        rows.extend(rates(tables[1], managers, True))
    return published.isoformat(), rows


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("scale", choices=SCALES)
    parser.add_argument("--step", type=str.upper, help="published teacher number or K2, K3, K4")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        title, count, managers = SCALES[args.scale]
        valid = [str(i) for i in range(1, count + 1)] + [k for label in managers for k in label.split(", ")]
        if args.step is not None and args.step not in valid:
            raise Invalid("Steps on this scale: " + ", ".join(valid))
        page = nzfetch.fetch_text(URL, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
        published, rows = parse(page, args.scale)
        matches = [r for r in rows if args.step is None or args.step in r["step"].split(", ")]
        if not matches:
            raise ValueError("Missing salary step")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=published)
        meta.update(scale=title, page_published=published, listed=len(rows), returned=len(matches),
                    total=len(matches), paging_complete=True, notice=NOTE)
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify Appendix 4 ({exc}). Check the Ministry page.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(meta["scale"], f"{meta['returned']} of {meta['listed']} rows | published {meta['page_published']}")
        print(NOTE)
        for row in data["results"]:
            print(row["role"], row["step"], row["qualification_notations"] or "—", "from", row["salary_from"],
                  "| NZD/year", row["annual_nzd"], "| indicative NZD/hour", row["indicative_hourly_nzd"])
        print(LICENCE, URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
