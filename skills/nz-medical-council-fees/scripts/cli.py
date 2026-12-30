#!/usr/bin/env python3
"""Read the fee tables published by the Medical Council of New Zealand."""
import html, re, unicodedata
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "www.mcnz.org.nz"
URL = "https://www.mcnz.org.nz/registration/forms-fees-and-checklists/fees/"
OWNER = "Medical Council of New Zealand"
NOTE = ("Published schedule only. Check Gazette annotations for levy inclusion, reduced fees and exceptions. "
        "Rows may overlap. No individual amount due inferred.")


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(text):
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def table_rows(block, section, skipped):
    table, = re.findall(r"<table\b[^>]*>(.*?)</table>", block, re.S)
    records = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    outside = re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)
    if (len(records) < 2 or len(records) != table.count("<tr") or len(records) != table.count("</tr>")
            or re.search(r"\browspan\s*=", table, re.I) or re.search(r"<t[dh]\b", outside) or clean(outside)):
        raise ValueError("Unexpected table layout")
    tail = block.split("</table>")[1]
    note = clean(tail)
    if note and (not note.startswith("Notes:") or damaged(tail)):
        raise ValueError("Unrecognised fee table note")
    rows = []
    group = None
    has_tier = False
    for i, record in enumerate(records):
        fields = [clean(c) for c in re.findall(r"<td\b[^>]*>(.*?)</td>", record, re.S)]
        stray = clean(re.sub(r"<td\b[^>]*>.*?</td>", "", record, flags=re.S))
        complete = (len(fields) == record.count("<td") == record.count("</td>") == 3
                    and not stray and not re.search(r"colspan|<th\b", record) and not damaged(record))
        if not i:
            if not complete or fields != ["", "GST Inclusive", "GST Exclusive"]:
                raise ValueError("Unrecognised GST columns")
            continue
        item = fields[0] if fields else ""
        if item == "Accreditation New Zealand-only training providers":
            if not complete or any(fields[1:]) or group or i == len(records) - 1:
                raise ValueError("Incomplete accreditation group")
            group = item
            has_tier = False
            continue
        if item.startswith("- "):
            if not group:
                raise ValueError("Missing fee group")
            has_tier = True
        elif group and item:
            if not has_tier:
                raise ValueError("Empty accreditation group")
            group = None
        if (not complete or not item
                or not all(re.fullmatch(r"\$(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}", v) for v in fields[1:])):
            skipped.append(f"{section} / {item or 'row ' + str(i)}")
            continue
        rows.append(dict(item=item, group=group, gst_inclusive=fields[1], gst_exclusive=fields[2],
                         section_note=note or None))
    return rows


def damaged(markup):
    return "�" in html.unescape(markup) or re.search(r"<(?:del|s|strike)\b|line-through", markup, re.I)


def schedule(page, today, skipped=None):
    if skipped is None:
        skipped = []
    page = re.sub(r"<!--.*?-->|<(script|style|template)\b.*?</\1>", "", page, flags=re.S | re.I)
    if ("</html>" not in page or "�" in re.sub(r"<tr\b.*?</tr>", "", page, flags=re.S)
            or re.search(r"""\brel\s*=\s*(?:['"](?:[^'"<>]*\s)?)?next\b|[?&](?:amp;)?(?:page|start)=\d""", page, re.I)):
        raise ValueError("Incomplete fee page")
    label, = re.findall(r"<h2>List of our fees effective from ([^<]+)</h2>", page)
    start = datetime.strptime(label, "%d %B %Y").date()
    if start.month != 7 or start.day != 1 or start > today:
        raise ValueError("Stale, future or unexpected fee period")
    notice, = re.findall(r'href="(/assets/Gazzette-notices/\d{4}-sl\d+\.pdf)"', page)
    if not notice.startswith(f"/assets/Gazzette-notices/{start.year}-") or f"fees payable from {label}" not in page:
        raise ValueError("Fee notice date mismatch")
    sections = re.findall(r'<a class="b-linkgroup__link" href="#([a-z0-9-]+)">(.*?)</a>', page, re.S)
    blocks = re.findall(r'<div class="b-content" id="([a-z0-9-]+)">(.*?)</div>', page, re.S)
    if (len(sections) < 2 or sections[0][0] != "setting-of-fees" or len(blocks) != len(sections)
            or len(set(k for k, _ in sections)) != len(sections) or page.count("<table") != len(blocks) - 1):
        raise ValueError("Incomplete fee sections")
    rows = []
    for (anchor, heading), (key, block) in zip(sections[1:], blocks[1:]):
        title, = re.findall(r"<h2\b[^>]*>(.*?)</h2>", block, re.S)
        if key != anchor or damaged(title) or damaged(heading) or not clean(title) or clean(title) != clean(heading):
            raise ValueError("Mismatched fee section")
        rows.extend(dict(section=clean(title), **r) for r in table_rows(block, clean(title), skipped))
    if len({(r["section"], r["group"], r["item"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate fee")
    return start.isoformat(), "https://" + HOST + notice, rows


def run(argv, today=None):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--section", help="part of published section heading")
    parser.add_argument("--item", help="part of fee name or subheading")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not plain(s) for s in (args.section, args.item)):
            raise Invalid("Supply non-blank search text")
        raw, _, final = nzfetch.fetch_bytes(URL, allowed_hosts=[HOST], timeout=15, max_bytes=600000)
        if final.partition("#")[0].removesuffix("/") != URL.removesuffix("/"):
            raise ValueError("Unexpected source redirect")
        page = raw.decode("utf-8")
        today = today or datetime.now(NZ).date()
        skipped = []
        start, notice, rows = schedule(page, today, skipped)
        section = plain(args.section or "")
        item = plain(args.item or "")
        matches = [r for r in rows if section in plain(r["section"])
                   and (item in plain(r["item"]) or item in plain(r["group"] or ""))]
        if not matches and skipped:
            raise ValueError(f"No verified match. Skipped {len(skipped)}: " + ", ".join(skipped))
        if not matches:
            raise Invalid("No matching fee in published tables. Omit filters for all sections.")
        meta = provenance(URL, OWNER, latest_data=start)
        meta.update(effective_from=start, currency="NZD", timezone="Pacific/Auckland", gazette_notice=notice,
                    total=len(rows) + len(skipped), returned=len(matches), paging_complete=True, warning=NOTE,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
        if skipped:
            meta["warning"] += f" Partial schedule. Skipped {len(skipped)}: " + ", ".join(skipped)
        if start < f"{today.year - (today.month < 7)}-07-01":
            meta["warning"] += " Historical fees only. The current financial year is missing."
        return result_envelope(matches, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Could not verify Council fee schedule ({exc})", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], meta["source_url"], meta["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "| NZD from", meta["effective_from"], "|", meta["returned"], "of", meta["total"], "fees")
        print(meta["warning"], meta["gazette_notice"])
        for r in data["results"]:
            print(r["section"], r["group"] or "", r["item"], "| incl GST", r["gst_inclusive"],
                  "| excl GST", r["gst_exclusive"])
            if r["section_note"]:
                print(" ", r["section_note"])
        print(URL, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
