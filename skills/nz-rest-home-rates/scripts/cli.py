#!/usr/bin/env python3
"""Read the Ministry's 2026–27 regional maximum contribution tables."""
import argparse
from collections import Counter
from datetime import date, datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Ministry of Health"
URL = "https://www.health.govt.nz/publications/maximum-contribution-applying-in-each-region-from-1-july-2026"
LICENCE = "Crown copyright, CC BY 4.0 unless otherwise specified"
LIMIT = "Maximum Contribution Weekly $ (GST Inclusive)"
HEADERS = [
    ["Part 1: Territorial Local Authority Region", LIMIT],
    ["Part 2: Statistical Area Region", "Statistical Area code 2 2023", LIMIT],
]
NOTE = ("2026–27 notice only. NZD per week including GST for contracted care. "
        "Name matches do not establish which region applies to a facility. "
        "Check Part 2 exceptions even when only Part 1 matches. No personal assessment.")


def plain(text, *, dash=" "):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", dash, text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def parse_table(table, part, expected, skipped):
    match = re.fullmatch(r"<thead>\s*<tr>(.*?)</tr></thead><tbody>(.*?)</tbody>", table, re.S)
    if not match:
        raise ValueError("Missing fee table boundaries.")
    header, body = match.groups()
    labels = re.findall("<th>(.*?)</th>", re.sub("</?strong>", "", header))
    lines = re.findall("<tr>(.*?)</tr>", body, re.S)
    if (labels != HEADERS[part - 1] or len(lines) != expected
            or re.sub("<tr>.*?</tr>", "", body, flags=re.S).strip()):
        raise ValueError(f"Changed Part {part} headings or row count.")
    # Suppress both sides of a collision. Row order cannot identify the correct rate.
    records, names, codes = [], Counter(), Counter()
    for pos, line in enumerate(lines, 1):
        cells = [re.sub("<[^>]*>", "", c) for c in re.findall("<td>(.*?)</td>", line, re.S)]
        name = html.unescape(cells[0]).strip() if cells else ""
        code = cells[1].strip() if part == 2 and len(cells) >= 2 else None
        # Count identifiers even when a different cell makes this row unusable.
        names[plain(name)] += 1
        codes[code] += 1
        label = f"Part {part} row {pos} {name}".strip()
        if (len(cells) != len(labels) or re.sub("<td>[^<>]*</td>", "", line).strip()
                or not plain(name) or not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*\.\d{2}", cells[-1])):
            skipped.append(label)
            continue
        if part == 2 and not re.fullmatch(r"[0-9]{6}", code or ""):
            skipped.append(label)
            continue
        records.append((label, name, code, cells[-1]))
    for label, name, code, amount in records:
        if names[plain(name)] > 1 or (code and codes[code] > 1):
            skipped.append(label)
            continue
        yield dict(part=part, region=name, sa2_2023=code, maximum_weekly_nzd_incl_gst=amount[1:].replace(",", ""))


def parse(page, today):
    if ("</html>" not in page or "\ufffd" in page or page.count("<table") != 2 or
            re.search(r'rel=["\x27]next|[?&]page=', page, re.I) or
            ">Maximum Contribution Applying in Each Region From 1 July 2026</span>" not in page or
            "this notice applies from <strong>1 July 2026</strong>" not in page or
            "<h2>Appendix: 2026–27 Maximum Contribution rates" not in page):
        raise ValueError("Unexpected notice, dates or table structure.")
    published, = re.findall(r'Publication date: </div>\s*<div class="field__item inline-block">\s*([^<]+)</div>', page)
    stamp = datetime.strptime(published.strip(), "%d %B %Y").date()
    if not date(2026, 6, 11) <= stamp <= today or not date(2026, 7, 1) <= today < date(2027, 7, 1):
        raise ValueError("Invalid publication date or outside the verified July 2026 to June 2027 period.")
    scope, = re.findall(r"<p>(The maximum contribution is the maximum weekly amount [^<]+)</p>", page)
    rule, = re.findall(r"<p>(The rate specified for the relevant region in Part 1 [^<]+)</p>", page)
    if "contracted care services" not in scope or "in which case the rate specified in Part 2 applies." not in rule:
        raise ValueError("Changed contracted care scope or exception rule.")
    first, second = re.findall("<table>(.*?)</table>", page, re.S)
    skipped = []
    rows = [*parse_table(first, 1, 72, skipped), *parse_table(second, 2, 32, skipped)]
    if {r["part"] for r in rows} != {1, 2}:
        raise ValueError("An entire table is unreadable.")
    return stamp.isoformat(), html.unescape(scope), html.unescape(rule), rows, skipped


def run(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("region", nargs="?", help="part of published name or exact 2023 SA2 code")
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        term = plain(args.region)
        if args.region is not None and not term:
            raise Invalid("Enter a non-empty region.")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.health.govt.nz"}, timeout=15, max_bytes=500_000)
        if final != URL:
            raise ValueError("The notice redirected.")
        page = body.decode("utf-8")
        published, scope, rule, rows, skipped = parse(page, nztime.now().date())
        code = re.fullmatch(r"(?:sa2 *[:-]? *)?([0-9]{6})", plain(args.region, dash="-"))
        note = NOTE
        matches = [r for r in rows if term in plain(r["region"]) or (code and code[1] == r["sa2_2023"])]
        if not matches and term in {"whanganui", "whanganui district"}:
            matches = [r for r in rows if plain(r["region"]) == "wanganui district"]
            if matches:
                note += " Spelling match only. The notice lists Wanganui District."
        if term and len(matches) > 1:
            matches.sort(key=lambda r: plain(r["region"]) != term)
            note += " Multiple place names matched. Exact names appear first. Check the region and SA2 code."
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=published)
        if skipped:
            note += f" Partial notice. Skipped {len(skipped)} rows. " + " | ".join(skipped)
        viewer = re.search(
            r'<a href="(https://www\.stats\.govt\.nz/geographic-boundary-viewer/)">Geographic Boundary Viewer</a>', page)
        if viewer:
            meta["boundary_viewer_url"] = viewer[1]
        meta.update(date_basis="Publication date, NZ", effective_from="2026-07-01", scope=scope,
                    exception_rule=rule, note=note, listed=len(rows) + len(skipped), total=len(matches),
                    skipped=len(skipped), skipped_rows=skipped, partial=bool(skipped), paging_complete=True)
        if not matches:
            if skipped:
                raise ValueError("No verified match in partial tables. " + note)
            raise Invalid("No matching published region or code. Facility rate unknown.")
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify residential care notice: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(OWNER, LICENCE)
        print(URL, "retrieved", meta["retrieved_at"])
        print("Published {latest_data} | effective {effective_from} | {total} of {listed}".format(**meta))
        print(meta["scope"], meta["exception_rule"], meta["note"], sep="\n")
        if "boundary_viewer_url" in meta:
            print("Geographic Boundary Viewer", meta["boundary_viewer_url"])
        for r in out["results"]:
            print("Part", r["part"], r["region"], r["sa2_2023"] or "", "NZD", r["maximum_weekly_nzd_incl_gst"])
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
