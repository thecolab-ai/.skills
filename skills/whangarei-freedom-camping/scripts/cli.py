#!/usr/bin/env python3
"""Read Whangārei District Council's freedom camping and no-camping lists."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.wdc.govt.nz"
BASE = "https://" + HOST
URL = BASE + "/Community/Facilities/Parks-and-recreation/Freedom-camping"
BYLAW = BASE + "/Council/Council-documents/Bylaws/Camping-in-Public-Places-Bylaw"
OWNER = "Whangārei District Council"
TERMS = "© Whangārei District Council. Personal, informational and non-commercial use only."
HEADINGS = ["Camping locations for a self contained vehicle", "Camping locations for a non-self contained vehicle",
            "Camping locations for people in a tent", "No camping areas"]
BLOCKED = re.compile(r"<(?:template|script|style|noscript|s|strike|del)\b|\bhidden\b|display\s*:\s*none|"
                     r"line-through|visibility\s*:\s*collapse|colspan|rowspan|\ufffd", re.I)


class Invalid(ValueError):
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


def require(ok):
    if not ok:
        raise ValueError("Unverified council list")


def text(raw):
    raw = re.sub(r'<span class="file-info">\(PDF,[^<]*\)</span>', "", raw)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())


def fold(value):
    return "".join(c for c in plain(value) if c.isalnum())


def site(raw, section, table):
    require(not BLOCKED.search(raw))
    location = raw
    spaces = stay = None
    if table:
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", raw, re.S)
        require(len(cells) == raw.count("<td") == raw.count("</td>") == 3)
        require(text(raw) == " ".join(text(c) for c in cells if text(c)))
        location = cells[0]
        spaces, stay = [text(c) or None for c in cells[1:]]
        require(stay is None or re.fullmatch(r"[1-9]\d* nights?", stay))
        require(spaces is None or not re.fullmatch(r"\d+ nights?", spaces))
    link, = re.findall(r'<a\b[^>]* href="([^"]+)"', location)
    require(re.fullmatch(r"/files/assets/public/[a-z0-9/-]+/freedom-camping/[a-z0-9-]+\.pdf", link))
    name = text(location)
    require(name and "(PDF," not in name)
    unknown = [key for key, value in [("spaces_text", spaces), ("max_stay", stay)] if table and not value]
    return dict(section=section, location=name, spaces_text=spaces, max_stay=stay,
                plan_url=BASE + link, unknown_fields=unknown)


def parse(page):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    require("</html>" in page and ">Freedom camping</h1>" in page and f'href="{BYLAW}"' in page
            and not re.search(r"""rel\s*=\s*['"]?next\b|[?&]page=""", page, re.I))
    body, = re.findall(r"<h2>About the Camping in Public Places bylaw</h2>(.*?)"
                       r"<h2>Public and commercial campgrounds</h2>", page, re.S)
    empty_page.no_next_page(page)
    body = body.replace('<i aria-hidden="true"></i>', "")
    scope, panels = body.split("<h2>Camping map</h2>")
    require("Council controlled" in text(scope) and "Department of Conservation" in text(scope))
    year, = re.findall(r"Camping in Public Places Bylaw (\d{4})", text(panels))
    parts = re.split(r"<h2>(.*?)</h2>", panels)
    require(parts[1::2] == HEADINGS and not BLOCKED.search(scope + parts[0]))
    groups, conditions = {}, []
    summaries = ["a certified self-contained vehicle.", "a non self-contained vehicle.", "a tent."]
    for i, section in enumerate(HEADINGS[:3]):
        content = parts[2 + 2*i]
        prefix, table, suffix = re.split(r"(<table\b.*?</table>)", content, flags=re.S)
        require(content.count("<table") == 1 and not BLOCKED.search(prefix + suffix))
        summary, = re.findall(r'<table\b[^>]* summary="([^"]+)"', table)
        require(summary.endswith(summaries[i]))
        labels = [text(cell) for cell in re.findall(r"<th\b.*?</th>", table, re.S)]
        require(labels == ["Location", "Number of spaces", "Max Stay"])
        header, rows, end = re.split(r"<tbody>(.*?)</tbody>", table, flags=re.S)
        blocks = re.findall(r"<tr\b.*?</tr>", rows, re.S)
        require(len(blocks) == rows.count("<tr") == rows.count("</tr>"))
        require(not BLOCKED.search(header + end) and not re.sub(r"<tr\b.*?</tr>", "", rows, flags=re.S).strip())
        groups[section] = blocks
        if not i:
            conditions = [text(x) for x in re.findall(r"<li\b.*?</li>", suffix, re.S)]
            require(conditions and "prohibited areas" in " ".join(conditions))
    intro, coastal, first, urban, last = re.split(r"<h3>(.*?)</h3>", parts[-1])
    require([coastal, urban] == ["Coastal", "Urban / Rural"] and "No one can camp" in text(intro)
            and not BLOCKED.search(intro))
    for label, raw in [(coastal, first), (urban, last)]:
        entries = re.findall(r"<p\b.*?</p>", raw, re.S)
        other = re.sub(r"<p\b.*?</p>", "", raw, flags=re.S)
        require(not text(other) and not BLOCKED.search(other) and "<a " not in other)
        groups[HEADINGS[-1] + " - " + label] = entries
    if not all(groups.values()):
        empty_page.check(page)
    rows, skipped = [], []
    for section, blocks in groups.items():
        parsed = []
        for pos, block in enumerate(blocks, 1):
            try:
                parsed.append(site(block, section, section in HEADINGS[:3]))
            except ValueError:
                skipped.append(f"{section}, entry {pos}: {text(block)[:75]}")
        counts = Counter(item["location"] for item in parsed)
        for item in parsed:
            if counts[item["location"]] > 1:
                skipped.append(f"{section}, duplicate {item['location']}")
            else:
                rows.append(item)
    require(rows or not any(groups.values()))
    return rows, dict(total=sum(map(len, groups.values())), section_counts={k: len(v) for k, v in groups.items()},
                      scope=text(scope), map_bylaw_year=year, self_contained_notes=conditions,
                      skipped=skipped, skipped_count=len(skipped), partial=bool(skipped))


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="Part of a location, macrons optional")
    parser.add_argument("--json", action="store_true", help="JSON is the default output")
    try:
        args = parser.parse_args(argv)
        term = fold(args.place or "")
        if args.place is not None and not any(c.isalnum() for c in term):
            raise Invalid("Supply location text")
        page = nzfetch.fetch_text(URL, allowed_hosts={HOST}, timeout=18, max_bytes=850000, same_page=True)
        rows, detail = parse(page)
        selected = [r for r in rows if term in fold(r["location"])]
        meta = provenance(URL, OWNER, licence=TERMS)
        meta.update(detail, latest_data=None, bylaw_url=BYLAW, timezone="Pacific/Auckland", paging_complete=True,
                    returned=len(selected), match="matched" if selected else ("unknown" if detail["partial"] else "no match"),
                    warning="No revision date. Council guide only. Read each section and plan separately. "
                            "Space wording may be seasonal or approximate. Blanks are unknown. "
                            "No permission, boundary, vacancy or current closure check. Confirm with Council and signs.")
        if not detail["total"]:
            meta["warning"] += " No sites listed in the Council sections. This does not establish camping permission."
        elif any(not count for count in detail["section_counts"].values()):
            meta["warning"] += " Some sections list no sites. This does not establish camping permission."
        if detail["total"] and not selected:
            message = "No match in the readable entries, and some could not be read" if detail["partial"] else "No listed location matches"
            return error_envelope(6 if detail["partial"] else 2, message + ". Camping permission unknown.", meta)
        return result_envelope(selected, meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        return error_envelope(code, str(exc) if code == 2 else "Cannot verify camping lists", provenance(URL, OWNER))


if __name__ == "__main__":
    data = lookup(sys.argv[1:])
    print(json.dumps(data, ensure_ascii=False))
    sys.exit(data.get("error", {}).get("code", 0))
