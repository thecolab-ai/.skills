#!/usr/bin/env python3
"""Read Thames-Coromandel council roadwork and event traffic notices."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Thames-Coromandel District Council"
SOURCE = "https://www.tcdc.govt.nz/Our-Services/Transport-Roads-and-Road-Safety/Road-and-Highway-Conditions"
HOST = "www.tcdc.govt.nz"
CREDIT = "© Thames-Coromandel District Council and related parties. Lawful personal non-commercial viewing only."
NOTICE = ("Current road status unknown. Notices may be stale or future plans. Dates as published, "
          "Pacific/Auckland. Excludes homepage alerts and general highway information. "
          "Schedule caption and file title may disagree. PDF coverage unverified.")
PANEL = '<div class="oc-wysiwyg-container-panel">'
CONTENT = '<div class="oc-wysiwyg-container-panel-content">'
GENERAL = {"State Highway Status", "State highway maintenance and recovery work (NZ Transport Agency Waka Kotahi)"}


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def road_text(value):
    value = re.sub(r"\b(?:sh|state highway)\s*(\d+[a-z]?)\b", r"state highway \1", plain(value))
    suffixes = {"rd": "road", "st": "street", "dr": "drive", "ave": "avenue"}
    return re.sub(r"\b(rd|st|dr|ave)\b\.?", lambda m: suffixes[m[1]], value)


def matcher(term):
    # A specific highway number must not match longer numbers or branches.
    key = road_text(term)
    boundary = r"\b" if re.search(r"\bstate highway \d+[a-z]?$", key) else ""
    pattern = re.compile(re.escape(key) + boundary)
    literal = plain(term)

    def matches(value):
        return (not boundary and literal in plain(value)) or bool(pattern.search(road_text(value)))

    return matches


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(s):
    s = re.sub(r"<br\b[^>]*>", " ", s, flags=re.I)
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", s)).split())


def schedule(section):
    # Keep both labels intact. The linked report and the caption can differ.
    block, = re.findall(r"Weekly planned works\s*</h2>(.*?)</div>", section, re.S)
    (path, title), = re.findall(r'<a href="(/files/assets/public/[a-zA-Z0-9_./-]+\.pdf)"[^>]* title="([^"]+)"',
                             block)
    caption, = re.findall(r"<em>(.*?)</em>", block, re.S)
    if (block.count("<a ") != 1 or "Road and footpath work schedule" not in text(block) or not path or ".." in path
            or not text(caption) or not text(title)):
        raise ValueError("Changed work schedule link")
    return dict(url="https://" + HOST + path, file_title=text(title), caption=text(caption))


def travel_times(section):
    paths = re.findall(r'<a href="https://www\.tcdc\.govt\.nz(/files/assets/public/[\w/-]+\.pdf)"'
                       r'[^>]*>Travel times around our district</a>', section)
    if len(paths) == 1:
        return "https://" + HOST + paths[0]


def parse(page):
    if "</html>" not in page or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\bnext\b|next\b)|load\s+more""", page, re.I):
        raise ValueError("Truncated or paginated notices")
    section, = re.findall(r"<!--normalTemplateStart-->(.*?)<!--normalTemplateEnd-->", page, re.S)
    if "Road and Highway Conditions</h1>" not in section or "latest road works" not in section:
        raise ValueError("Roadworks section missing or unreadable")
    panels = section.split(PANEL)[1:]
    if len(panels) != section.count(CONTENT) or len(re.findall(r"<h3\b", section)) != section.count("</h3>"):
        raise ValueError("Incomplete panel boundaries")
    rows, skipped, seen = [], [], set()
    for pos, panel in enumerate(panels, 1):
        header, body = panel.split(CONTENT)
        heading, = re.findall(r"<h3>(.*?)</h3>", header, re.S)
        title = text(heading)
        if title in seen:
            if title in GENERAL:
                raise ValueError("Repeated general panel")
            skipped.append(title or f"panel {pos}")
            continue
        if title in GENERAL:
            seen.add(title)
            continue
        body, sep, after = body.partition("</div>")
        parts = re.findall(r"<p\b[^>]*>(.*?)</p>", body, re.S)
        paragraphs = [text(p) for p in parts if text(p)]
        if (not title or not paragraphs or "\ufffd" in title + body or not sep or not after.lstrip().startswith("</div>")
                or len(parts) != body.count("</p>") or len(parts) != len(re.findall(r"<p\b", body))
                or re.search(r"<(?:img|ul|ol|div|table|iframe|s|strike|del)\b", heading + body, re.I)
                or " ".join(paragraphs) != text(re.sub(r"</p>", " ", body))):
            skipped.append(title or f"panel {pos}")
            continue
        seen.add(title)
        rows.append(dict(title=title, paragraphs=paragraphs))
    if not GENERAL <= seen or section.count("<h3>") != len(panels) + 2:
        raise ValueError("No verifiable notices or changed panel layout")
    link = schedule(section)
    if any("\ufffd" in value for value in link.values()):
        raise ValueError("Unreadable work schedule")
    return rows, skipped, link, travel_times(section)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="substring of a notice heading or text")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        if args.search is not None and not plain(args.search):
            raise Invalid("Supply text or omit --search")
        matches_text = matcher(args.search)
        body, _, final = nzfetch.fetch_bytes(SOURCE, allowed_hosts={HOST}, timeout=15, max_bytes=1500000)
        if final != SOURCE:
            raise ValueError("Unexpected council redirect")
        rows, skipped, link, times = parse(body.decode("utf-8", "replace"))
        meta = provenance(SOURCE, OWNER, licence=CREDIT)
        meta.update(schedule=link, partial=bool(skipped) or not rows, skipped=skipped,
                    skipped_count=len(skipped), timezone="Pacific/Auckland", notice=NOTICE)
        if not rows:
            meta.update(paging_complete=False)
            return error_envelope(6, "Cannot verify local notices. Road status unknown.", meta)
        matches = [r for r in rows if any(matches_text(s) for s in [r["title"], *r["paragraphs"]])]
        if not matches:
            if skipped:
                return error_envelope(6, "Cannot verify match. Road status unknown.", meta)
            raise Invalid("No matching council notice. Road status unknown.")
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    source_updated=None)
        if times:
            meta["travel_times_url"] = times
        return result_envelope(matches, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 6
        if isinstance(exc, Invalid):
            code = 2
        elif isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(SOURCE, OWNER, licence=CREDIT),
                              retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], SOURCE, m["retrieved_at"], file=sys.stderr)
        if "schedule" in m:
            print(CREDIT, m["notice"], file=sys.stderr)
            print("Schedule caption {caption} | File title {file_title} | {url}".format(**m["schedule"]), file=sys.stderr)
            if m["skipped"]:
                print("PARTIAL. Skipped", m["skipped_count"], *m["skipped"], file=sys.stderr)
    else:
        print(CREDIT, SOURCE, "retrieved", m["retrieved_at"])
        print("{returned} of {total} notices | one page | update date unknown".format(**m))
        print(m["notice"])
        print("Schedule caption {caption} | File title {file_title} | {url}".format(**m["schedule"]))
        if "travel_times_url" in m:
            print("Council travel times PDF (contents unverified)", m["travel_times_url"])
        if m["partial"]:
            print("PARTIAL. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print(row["title"], *row["paragraphs"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
