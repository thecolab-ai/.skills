#!/usr/bin/env python3
"""Read annual NZD base scales in the Secondary Teachers’ Collective Agreement."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "ppta.org.nz"
URL = "https://ppta.org.nz/collective-agreements/secondary-teachers-collective-agreement-stca/part-4-remuneration"
OWNER = "PPTA Te Wehengarua"
LICENCE = "© PPTA. Text CC BY 4.0. Filtered and reformatted."
PERIODS = ["until 27 January 2026", "28 January 2026", "28 January 2027"]
GROUP = r"G(?:[1-5]|3\+)[EM]?"
NOTE = ("Dated 2025–27 agreement only. Rates may be outdated or future. NZ calendar dates. "
        "Base salary excludes allowances. Individual placement and entitlement unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(text):
    return " ".join(html.unescape(re.sub("<[^>]+>", " ", text)).split())


def rates(table, prefix, skipped):
    rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if (len(rows) != 11 or table.count("<tr") != 11 or table.count("</tr>") != 11
            or table.count("<td") != sum(row.count("<td") for row in rows)):
        raise ValueError("Incomplete scale")
    cells = [[clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", r, re.S)] for r in rows]
    if cells[0] != ["Step", "Qualification Groups", *["Rates effective " + p for p in PERIODS]]:
        raise ValueError("Changed salary periods or columns")
    labels = [row[0] for row in cells[1:] if row]
    results = []
    for index, row in enumerate(cells[1:], 1):
        step = prefix + str(index)
        if (len(row) != 5 or rows[index].count("<td") != 5 or row[0] != step or labels.count(step) != 1
                or clean(rows[index]) != " ".join(filter(None, row))
                or (row[1] and not all(re.fullmatch(GROUP, label) for label in row[1].split(", ")))
                or any(not re.fullmatch(r"\$[1-9]\d{1,2},\d{3}", value) for value in row[2:])):
            skipped.append(dict(step=step, reason="Invalid step, qualification group or salary"))
            continue
        _, groups, *values = row
        amounts = [int(value[1:].replace(",", "")) for value in values]
        results.append(dict(step=step, qualification_groups=groups or None,
                            annual_nzd=[dict(effective=p, amount=a) for p, a in zip(PERIODS, amounts)]))
    return results


def parse(page, details=None):
    if ("</html>" not in page or "Part 4: Remuneration" not in page
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next(?=["'\s])|next(?=[\s/>]))""", page, re.I)
            or re.search(r"service unavailable|under maintenance", page, re.I)):
        raise ValueError("Incomplete Part 4")
    stamp, = re.findall(r"Last modified on \w+, (\d+ \w+ \d{4}) \d\d:\d\d", page)
    modified = datetime.strptime(stamp, "%d %B %Y").date()
    if modified > datetime.now(NZ).date():
        raise ValueError("Future modification date")
    parts = re.split(r"<table\b[^>]*>(.*?)</table>", page, maxsplit=2, flags=re.S)
    before, trained, middle, untrained, after = parts
    _, first, trained_scope = clean(before).rpartition("4.1.1 Base Salary Scale – Trained Teachers")
    _, second, untrained_scope = clean(middle).rpartition("4.1.3 Base Scale – Untrained Teachers")
    if not first or not second or not clean(after).startswith("4.1.4 "):
        raise ValueError("Scale headings changed")
    skipped = []
    if details is not None:
        details["skipped"] = skipped
        details["trained"] = trained_scope.strip().removesuffix("Unified Base Salary Scale for Trained Teachers:").strip()
        details["untrained"] = untrained_scope.strip()
    return modified.isoformat(), {"trained": rates(trained, "", skipped), "untrained": rates(untrained, "U", skipped)}


def has_group(row, group):
    labels = (row["qualification_groups"] or "").split(", ")
    return any(label == group or label.rstrip("EM") == group for label in labels)


def step_label(value):
    if re.search(r"[-‐-―−]", value) and not re.fullmatch(r"U \d+", plain(value).upper()):
        raise Invalid("Supply one salary step.")
    return plain(value).upper().replace("U ", "U")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("scale", choices=["trained", "untrained"], type=plain)
    lookup = parser.add_mutually_exclusive_group()
    lookup.add_argument("--step", type=step_label,
                        help="1 to 10 for trained or U1 to U10 for untrained")
    lookup.add_argument("--group", type=lambda s: plain(s).upper(), help="printed qualification label, e.g. G3+ or G2M")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        prefix = "U" if args.scale == "untrained" else ""
        if args.step is not None and args.step not in [prefix + str(i) for i in range(1, 11)]:
            raise Invalid(f"Use {prefix}1 to {prefix}10 on this scale.")
        if args.group is not None and not re.fullmatch(GROUP, args.group):
            raise Invalid("Supply a qualification group such as G3+, G4E or G2M.")
        body, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
        if final != URL:
            raise ValueError("Redirect changed the agreement page")
        details = {}
        modified, scales = parse(body.decode("utf-8"), details)
        skipped = details["skipped"]
        rows = scales[args.scale]
        matches = [r for r in rows if (not args.step or args.step == r["step"])
                   and (not args.group or has_group(r, args.group))]
        if not matches:
            if skipped:
                raise ValueError(f"Cannot verify requested rates. Skipped {len(skipped)} rows {skipped}")
            raise Invalid("Group label absent from this scale. Omit --group to list all printed labels.")
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=modified)
        meta.update(scale=args.scale, scale_scope=details[args.scale] or None,
                    page_modified=modified, listed=10, returned=len(matches),
                    total=len(matches), paging_complete=True, notice=NOTE, partial=bool(skipped),
                    skipped_count=len(skipped), skipped=skipped)
        if args.group:
            meta["notice"] += " Only explicitly labelled rows shown. E means entry and M maximum."
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, OverflowError) as exc:
        return error_envelope(6, f"Could not verify PPTA salary scales ({exc}). Check the PPTA page.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, meta["retrieved_at"], file=sys.stderr)
    else:
        print(meta["scale"], f"{meta['returned']} of {meta['listed']} rows | modified {meta['page_modified']}")
        if meta["scale_scope"]:
            print(meta["scale_scope"])
        print(meta["notice"])
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], meta["skipped"])
        for row in data["results"]:
            print(row["step"], row["qualification_groups"] or "—", "| NZD/year",
                  " | ".join(f"{r['effective']} {r['amount']:,}" for r in row["annual_nzd"]))
        print(LICENCE, URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
