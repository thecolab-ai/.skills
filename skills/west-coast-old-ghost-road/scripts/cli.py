#!/usr/bin/env python3
"""Read Old Ghost Road section tables as published by the trail trust."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

BASE = "https://oldghostroad.org.nz/"
OWNER = "Mōkihinui-Lyell Backcountry Trust"
PAGES = {
    "times": ("travel-times-distances/", "202243", "Travel times & distances", 7),
    "notices": ("trail-status/", "202234", "Trail status", 6),
}
WARN = ("Page modification may be old. Sections have no observation date. "
        "Current access, conditions and safety are unknown. Times are published estimates.")
BLOCK = re.compile(
    r'<(div|h4|h5) class="et_pb_(text_inner|module_header|blurb_description|toggle_title|toggle_content clearfix)">'
    r'(.*?)</\1>', re.S)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.casefold()) if not unicodedata.combining(c))


def parse_section(title, fields, topic):
    start, end = title.split(" to ")
    if not start or not end:
        raise ValueError("Missing section endpoint")
    row = {"section": title, "from": start, "to": end}
    if topic == "notices":
        keys, values = zip(*fields) if fields else ([], [])
        if (keys != ("toggle_title", "toggle_content clearfix", "module_header", "blurb_description")
                or values[0] != "Section Advisories" or values[2] != "STATUS"
                or values[3] not in ("OPEN", "CLOSED")):
            raise ValueError("Missing advisory or unrecognised status panel")
        return dict(row, published_label=values[3], advisory=values[1])
    if len(fields) != 6:
        raise ValueError("Incomplete travel panel")
    for i, label in enumerate(["Distance", "biking time", "tramping time"]):
        header, (key, value) = fields[2*i:2*i+2]
        if header != ("module_header", label) or key != "blurb_description":
            raise ValueError("Unrecognised travel field")
        if i == 0:
            if not re.fullmatch(r"[1-9]\d*\s*km", value):
                raise ValueError("Missing distance in kilometres")
            row["distance"] = value
        else:
            match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[–-]\s*(\d+(?:\.\d+)?) hours", value.lower())
            if not match or not 0 < float(match[1]) <= float(match[2]):
                raise ValueError("Missing or invalid hours")
            row[label.replace(" ", "_")] = value.lower()
    return row


def sections(page, topic):
    _, number, heading, count = PAGES[topic]
    if (page.count("</html>") != 1 or "\ufffd" in page or re.search(r"""rel=['"]next['"]""", page)
            or f'href="{BASE}wp-json/wp/v2/pages/{number}"' not in page):
        raise ValueError("Unexpected or incomplete trail page")
    article, = re.findall(r"<article\b[^>]*>(.*?)</article>", page, re.S)
    blocks = []
    for _, key, raw in BLOCK.findall(article):
        value = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())
        if not value or (key != "text_inner" and re.search(r"<(?:img|div|iframe|script)\b", raw)):
            raise ValueError("Empty or unsupported trail content")
        blocks.append((key, value))
    if not blocks or blocks[0][1].casefold() != heading.casefold():
        raise ValueError("Missing trail heading")
    if topic == "notices" and (len(blocks) < 2 or "trail status" not in blocks[1][1].lower()):
        raise ValueError("Unexpected status introduction")
    blocks = blocks[2 if topic == "notices" else 1:]
    width = 5 if topic == "notices" else 7
    if len(blocks) != count * width or article.count("et_pb_blurb_description") != count * (1 if width == 5 else 3):
        raise ValueError("Changed section count")
    rows = []
    for i in range(0, len(blocks), width):
        key, title = blocks[i]
        row = parse_section(title, blocks[i+1:i+width], topic)
        if key != "text_inner" or (rows and fold(rows[-1]["to"]) != fold(row["from"])):
            raise ValueError("Missing or reordered section")
        rows.append(row)
    if len({r["section"] for r in rows}) != count:
        raise ValueError("Duplicate section")
    return rows


def lookup(args, url):
    rows = sections(nzfetch.fetch_text(url, timeout=12, allowed_hosts={"oldghostroad.org.nz"}), args.topic)
    query = fold(args.place.strip())
    selected = [r for r in rows if query in fold(r["from"]) or query in fold(r["to"])]
    if not selected:
        raise Invalid("No matching section endpoint on this page")
    meta_url = BASE + "wp-json/wp/v2/pages/" + PAGES[args.topic][1] + "?_fields=link,modified_gmt"
    info = nzfetch.fetch_json(meta_url, timeout=12, allowed_hosts={"oldghostroad.org.nz"})
    if not isinstance(info, dict) or info.get("link") != url:
        raise ValueError("Wrong page metadata")
    stamp = datetime.strptime(str(info.get("modified_gmt")), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    if stamp > datetime.now(timezone.utc):
        raise ValueError("Future page update")
    meta = provenance(url, OWNER, licence="Trust copyright", latest_data=stamp.isoformat())
    meta.update(date_source=meta_url, date_basis="WordPress page modified (UTC)", page_total=len(rows),
                returned=len(selected), partial=True, paging_complete=True, warning=WARN)
    return result_envelope(selected, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("topic", choices=PAGES)
    parser.add_argument("--place", help="substring of either endpoint")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += PAGES[args.topic][0]
        if args.place is not None and not fold(args.place.strip()):
            raise Invalid("Supply non-empty endpoint text")
        args.place = args.place or ""
        result = lookup(args, url)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = "network error: " if code in (4, 5) else "Section information unknown. "
        result = error_envelope(code, msg + str(exc), provenance(url, OWNER),
                                retry_after=getattr(exc, "retry_after", None))
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(url, result["error"]["message"], file=sys.stderr)
    else:
        meta = result["meta"]
        print(f"{OWNER} | {url} | page modified {meta['latest_data']} | retrieved {meta['retrieved_at']}")
        print(f"{meta['returned']} of {meta['page_total']} sections | {WARN}")
        for row in result["results"]:
            if args.topic == "times":
                print(f"{row['section']} | {row['distance']} | biking {row['biking_time']} | tramping {row['tramping_time']}")
            else:
                print(f"{row['section']} | published label {row['published_label']} | advisory {row['advisory']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
