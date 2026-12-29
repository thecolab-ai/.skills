#!/usr/bin/env python3
"""Read Australian passport and travel document fees in New Zealand."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from source_markup import visible_html
from nztime import NZ  # noqa: E402

URL = "https://newzealand.embassy.gov.au/wltn/passportfees.html"
HOST = "newzealand.embassy.gov.au"
OWNER = "Australian High Commission, New Zealand (Department of Foreign Affairs and Trade)"
LICENCE = "CC BY 4.0 for covered material"
NOTE = ("Applications in New Zealand only. Published amounts, no currency conversion. "
        "No separate surcharge or total shown means unknown.")
GROUPS = {
    "adult": ("Adult passport, 10-year validity", "Total Adult cost"),
    "child-16-17": ("Child passport for 16–17-year-olds, 10-year validity", "Total cost for 16–17-year-olds"),
    "child-0-15": ("Child passport for 0–15-year-olds, 5-year validity", "Total cost for 0–15-year-olds"),
    "senior": ("Senior passport (75 years or older), 5-year validity", "Total Senior cost"),
}
SINGLE = {
    "replacement": ("Replacement passport (if current passport with at least 2 years validity remaining "
                    "is full or has minor damage, or requires a non-gratis name change-conditions apply)"),
    "emergency": "Emergency passport (for adults or children, only if eligible)",
}
OTHER = {"document-of-identity": "Document of identity", "certificate-of-identity": "Certificate of Identity",
         "convention": "Convention Travel Document"}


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


def document_key(text):
    return plain(text).replace(" ", "-")


def withdrawn(node):
    return (node.tag in {"del", "s", "strike", "template"} or "hidden" in node.attrib
            or node.get("aria-hidden", "").lower() == "true"
            or bool(re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|line-through", node.get("style", ""), re.I)))


def prices(body, section):
    table = ET.fromstring(body.replace("&ndash;", "–").replace("&nbsp;", " "))
    if [node.tag for node in table] != ["tbody"] or not len(table[0]):
        raise ValueError("Missing fee schedule")
    if withdrawn(table) or withdrawn(table[0]):
        raise ValueError("Hidden fee schedule")
    rows = []
    for i, tr in enumerate(table[0]):
        if tr.tag != "tr":
            raise ValueError("Unexpected table structure")
        cells = [" ".join("".join(c.itertext()).split()) for c in tr]
        valid = len(cells) == 3 and not any(map(withdrawn, tr.iter())) and all(
            c.tag == "td" and {"colspan", "rowspan"}.isdisjoint(c.attrib) for c in tr
        )
        if i == 0:
            if not valid or cells != [section, "AUD", "NZD"]:
                raise ValueError("Unexpected document or currency headers")
            continue
        label = cells[0] if cells else ""
        if not valid or not all(re.fullmatch(r"\$[1-9][0-9]*", v) for v in cells[1:]):
            rows.append(dict(label=label, aud=None, nzd=None))
        else:
            rows.append(dict(label=label, aud=int(cells[1][1:]), nzd=int(cells[2][1:])))
    if not rows:
        raise ValueError("Missing fee rows")
    return rows


def documents(lines, expected, skipped):
    # Anchor each document by its own name. A missing row must never shift
    # another document's surcharge or total into its place.
    labels = [plain(line["label"]) for line in lines]
    primary = [plain(name[0] if key in GROUPS else name) for key, name in expected.items()]
    if not set(primary).intersection(labels):
        raise ValueError("Unrecognised document table")
    # Extra copies of known rows are ambiguous for that document only.
    expected_count = sum(3 if key in GROUPS else 1 for key in expected)
    duplicates = sum(max(0, labels.count(label) - 1) for label in primary)
    if len(lines) > expected_count + duplicates:
        raise ValueError("Unexpected additional fee rows. Check the original tables")
    for key, name in expected.items():
        names = (name[0], "Overseas processing surcharge", name[1]) if key in GROUPS else (name,)
        wanted = list(map(plain, names))
        if labels.count(wanted[0]) != 1:
            skipped.append(f"{key}: missing, changed or duplicate document label")
            continue
        i = labels.index(wanted[0])
        group = lines[i:i + len(names)]
        if labels[i:i + len(names)] != wanted or any(line["aud"] is None for line in group):
            skipped.append(f"{key}: incomplete fees or changed labels")
            continue
        fee = group[0]
        surcharge = total = None
        if key in GROUPS:
            _, surcharge, total = group
            if any(fee[unit] + surcharge[unit] != total[unit] for unit in ("aud", "nzd")):
                skipped.append(f"{key}: published fee components and total disagree")
                continue
        yield dict(document=key, fee=fee, overseas_surcharge=surcharge, published_total=total)


def parse(page, today):
    page = visible_html(page)
    paging = r"""\brel\s*=\s*(?:['"][^'"<>]*\bnext\b|next\b)"""
    if "</html>" not in page or "\ufffd" in page or re.search(paging, page, re.I):
        raise ValueError("Incomplete fee page")
    stamp, = re.findall(r"<h3><strong>Australian Passport Fees as of ([^<]+)</strong></h3>", page)
    effective = datetime.strptime(stamp, "%d %B %Y").date()
    if effective > today:
        raise ValueError(f"Schedule dated {effective} in the future. Fees unknown")
    first, second = re.findall(r"<table\b.*?</table>", page, re.S)
    fees = prices(first, "Passport application fee")
    others = prices(second, "Other Travel Documents and Services")
    skipped = []
    rows = list(documents(fees, GROUPS | SINGLE, skipped))
    rows.extend(documents(others, OTHER, skipped))
    return effective.isoformat(), rows, skipped


def lookup(args):
    raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={HOST}, timeout=15, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    page = raw.decode("utf-8", "replace")
    today = datetime.now(NZ).date()
    effective, rows, skipped = parse(page, today)
    matches = [r for r in rows if not args.document or r["document"] == args.document]
    meta = provenance(URL, OWNER, licence=LICENCE, latest_data=effective)
    meta.update(total_documents=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                warning=NOTE, partial=bool(skipped), skipped_count=len(skipped), skipped=skipped)
    if not matches:
        return error_envelope(6, "Cannot verify requested fees. Skipped " + ", ".join(skipped), meta)
    if int(effective[:4]) < today.year:
        meta["warning"] += " Previous year’s schedule or older. Confirm fees before paying."
    return result_envelope(matches, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--document", type=document_key, choices=tuple(GROUPS | SINGLE | OTHER))
    parser.add_argument("--json", action="store_true")
    try:
        data = lookup(parser.parse_args(argv))
    except (ValueError, KeyError, ET.ParseError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, InputError):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        prefix = {4: "network error: ", 5: "network error: ", 6: "Cannot verify Australian passport fees in NZ: "}
        data = error_envelope(code, prefix.get(code, "") + str(exc), provenance(URL, OWNER, licence=LICENCE),
                              retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print(f"{OWNER} | {URL} | as of {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['total_documents']} documents on one page. {meta['warning']}")
        if meta["partial"]:
            print(f"Skipped {meta['skipped_count']} documents", *meta["skipped"], sep="\n")
        for row in data["results"]:
            for key in ("fee", "overseas_surcharge", "published_total"):
                line = row[key]
                if line:
                    print(f"{line['label']} | AUD {line['aud']} | NZD {line['nzd']}")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
