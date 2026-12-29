#!/usr/bin/env python3
"""Read Nelson City Council mountain bike trail status labels."""
import html
import argparse
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

from nztime import NZ  # noqa: E402

URL = "https://www.nelson.govt.nz/5community/2recreation/cycling-and-walking/trail-status"
OWNER = "Nelson City Council"
LICENCE = "© Nelson City Council. Personal, non-commercial use only."
TERMS = "https://www.nelson.govt.nz/terms-conditions/copyright"
NOTE = ("Published trail labels only. The council updates on status changes. Closures under 24 hours may be "
        "missing. Access and present conditions unknown even for Open trails. Observe on-site signs.")


class InputError(Exception):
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


def clean(text):
    return " ".join(unescape(text).split())


def trail_name(value):
    name = re.sub(r"[()]", " ", plain(value))
    # The council prints trail codes such as P51 without a separator.
    return re.sub(r"\b([a-z])\s+(?=\d)", r"\1", " ".join(name.split()))


def parse(page, today):
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if (not page.rstrip().endswith("</html>") or "\ufffd" in page or "Mountain Bike Trail Status" not in page
            or re.search(r"""\bhref\s*=\s*['"]?(?:[^<>"'\s]*/)?page/\d+\b|"""
                         r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&](?:amp;)?page=|class=['"]pagination""", page, re.I)):
        raise ValueError("Incomplete or paged trail report")
    stamp, = re.findall(r"<strong>Last updated: </strong>([^<]+)", page)
    day = datetime.strptime(clean(stamp), "%d %B %Y").date()
    if day > today:
        raise ValueError("Future council update")
    raw, = re.findall(r"<table\b[^>]*>(.*?)</table>", page, re.S)
    if "less than 24hrs" not in page or page.count("<table") != 1:
        raise ValueError("Coverage note or table changed")
    # HTML punctuation entities are not predefined in XML.
    raw = re.sub(r"&([a-zA-Z]+);", lambda m: f"&#{html.entities.name2codepoint[m[1]]};"
                 if m[1] in html.entities.name2codepoint else m[0], raw)
    root = ET.fromstring(raw.replace("<br>", "<br/>").replace("\xa0", " "))
    if (root.tag != "tbody" or not len(root) or
            any(x.tag not in ("tbody", "tr", "td", "strong", "br") for x in root.iter())):
        raise ValueError("Unexpected table structure")
    rows, groups, keys, skipped = [], set(), set(), []
    group = None
    for i, row in enumerate(root):
        if row.tag != "tr" or any(c.tag != "td" or "rowspan" in c.attrib for c in row):
            raise ValueError("Unexpected row or merged cells")
        values = [" ".join(" ".join(c.itertext()).split()) for c in row]
        if len(values) == 1 and row[0].get("colspan") == "3":
            if not i or not values[0] or values[0] in groups:
                raise ValueError("Empty or repeated trail group")
            group = values[0]
            groups.add(group)
            continue
        if len(values) < 2 or any("colspan" in c.attrib for c in row):
            raise ValueError("Ambiguous group or merged trail row")
        if not i:
            if values != ["Trail Name", "Current Status", "Further Information"]:
                raise ValueError("Changed trail headers")
            continue
        if not group:
            raise ValueError("Missing trail group")
        name = values[0]
        # A conflicting row makes even a recognised label ambiguous.
        if name:
            if (group, name) in keys:
                raise ValueError("Duplicate trail")
            keys.add((group, name))
        if not name or len(values) != 3 or values[1] not in ("Open", "Closed"):
            skipped.append(dict(group=group, name=name or f"Row {i+1}", reason="Missing cells, name or unrecognised status"))
            continue
        name, label, info = values
        rows.append(dict(group=group, trail=name, label=label, further_information=info if plain(info) else None))
    if (root.text or "").strip() or any((item.tail or "").strip() for item in root):
        raise ValueError("Unexpected trail table content")
    if skipped and not rows:
        raise ValueError("No verifiable trail rows")
    return rows, day, sorted(groups - {row["group"] for row in rows + skipped}), skipped


def read(argv):
    meta = provenance(URL, OWNER, licence=LICENCE)
    parser = Parser(description="Read Nelson City Council trail notices", allow_abbrev=False)
    parser.add_argument("--trail", help="part of trail name")
    parser.add_argument("--group", help="full group name")
    parser.add_argument("--label", type=plain, choices=("open", "closed"))
    parser.add_argument("--note", help="text in Further Information, such as a road name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        for arg in (args.trail, args.group, args.note):
            if arg is not None and not any(c.isalnum() for c in plain(arg)):
                raise InputError("Supply search text")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts={"www.nelson.govt.nz"}, max_bytes=500_000, timeout=24)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        today = datetime.now(NZ).date()
        rows, day, empty, skipped = parse(page, today)
        group, trail, note = plain(args.group), trail_name(args.trail), plain(args.note)
        result = [r for r in rows if (not args.label or r["label"].lower() == args.label)
                  and (not group or group == plain(r["group"]))
                  and trail in trail_name(r["trail"]) and note in plain(r["further_information"])]
        meta = provenance(URL, OWNER, licence=LICENCE, latest_data=day.isoformat())
        meta.update(scope=NOTE, total=len(rows)+len(skipped), returned=len(result), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    latest_data_basis="Council page last updated, NZ date", over_30_days_old=(today-day).days > 30,
                    terms_url=TERMS)
        if not rows:
            meta["scope"] += " No trails listed. Trail status unknown."
        elif empty:
            meta["scope"] += f" No trails listed for {', '.join(empty)}. Trail status unknown."
        if skipped and not result:
            raise ValueError(f"No verified match. Skipped {len(skipped)}: {skipped}")
        if rows and not result and plain(args.group) not in {plain(group) for group in empty}:
            raise InputError("No matching council listing. Trail status unknown.")
        return result_envelope(result, meta)
    except InputError as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) or exc.status == 405 else 5
        return error_envelope(code, f"Nelson City Council unavailable: {exc}", meta, retry_after=exc.retry_after)
    except (ValueError, ET.ParseError) as exc:
        return error_envelope(6, f"Check council trail table: {exc}", meta)


def main(argv):
    data = read(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        m = data["meta"]
        flag = " (over 30 days old)" if m["over_30_days_old"] else ""
        print(f"Nelson City Council | updated {m['latest_data']} NZ{flag} | {m['returned']} of {m['total']} trails")
        print(m["scope"])
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], m["skipped"])
        print(URL, "retrieved", m["retrieved_at"])
        print(LICENCE, TERMS)
        for r in data["results"]:
            print(r["group"], r["trail"], r["label"], r["further_information"] or "No note shown", sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
