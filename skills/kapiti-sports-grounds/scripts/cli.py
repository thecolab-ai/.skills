#!/usr/bin/env python3
"""Read published Kāpiti sports ground labels and the board timestamp."""
import argparse
import unicodedata
import html
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
from nztime import NZ  # noqa: E402

OWNER = "Kāpiti Coast District Council"
BOARD = ("https://www.kapiticoast.govt.nz/explore-kapiti/recreation/parks-and-reserves/"
         "sportsgrounds/sports-ground-status/")
NOTE = ("Council board labels only. Current access and match cancellations unknown. Winter weekday updates "
        "by 2.30pm on business days (April–September). No summer closure notifications. "
        "Weekend closures are communicated separately.")
FIELD = re.compile(
    r'<div class="play-area" data-name="([^"]+)" data-status="(open|closed)">\s*'
    r'<div class="play-area-name">([^<]+)</div>\s*<div class="play-area-status">\s*'
    r'<div class="status-box status-(open|closed) flex-grow-1">([^<]+)</div>\s*</div>\s*</div>')


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fold(text):
    return plain(text)


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def notice_body(main, start):
    """Return all content through the matching closing div, including nested paragraphs."""
    depth = 1
    for tag in re.compile(r"<(/?)div\b[^>]*>", re.I).finditer(main, start):
        depth += -1 if tag[1] else 1
        if not depth:
            return main[start:tag.start()]
    raise ValueError("Incomplete notice")


def parse(page, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if ("</html>" not in page or "<!--" in page
            or re.search(r"""<a\b[^>]*\bhref\s*=\s*["']?\?page=\d+""", page, re.I)
            or re.search(r"""\brel\s*=\s*(?:["'][^"'<>]*\b)?next\b""", page, re.I)):
        raise ValueError("Incomplete or paged board")
    main, = re.findall(r"<main\b[^>]*>(.*?)</main>", page, re.S)
    for phrase in ("2.30pm on business days", "no sports ground closure notifications over the summer",
                   "For weekend closures", "1 April–30 September", "1 October–31 March"):
        if phrase not in clean(main):
            raise ValueError("Check seasonal reporting conditions")
    raw, = re.findall(r'<label class="lastupdated">Last updated:</label>\s*([^<]+)</div>', main)
    stamp = datetime.strptime(clean(raw), "%I.%M%p, %A %d %B %Y").replace(tzinfo=NZ)
    if stamp > now or stamp.strftime("%A") != clean(raw).split(", ")[1].split()[0]:
        raise ValueError("Future or contradictory board timestamp")
    notices = []
    for match in re.finditer(r'<span class="statusbox-title">(.*?)</span>\s*(?:</div>\s*)?'
                             r'<div class="statusbox-content">', main, re.S):
        title, body = match[1], notice_body(main, match.end())
        if not clean(title) or re.search(r"<(?:del|s|strike)\b|line-through|\ufffd", html.unescape(title + body), re.I):
            raise ValueError("Incomplete notice")
        notices.append(dict(heading=clean(title), text=clean(body)))
    if not len(notices) == main.count('class="statusbox-title"') == main.count('class="statusbox-content"'):
        raise ValueError("Changed notice layout")
    index, = re.findall(r'<select name="sportsGround"[^>]*>(.*?)</select>', main, re.S)
    options = re.findall(r'<option value="([^"|]+)\|([^"]+)">([^<]+)</option>', index)
    expected = {(clean(park), clean(suburb)) for suburb, park, name in options if clean(park) == clean(name)}
    if not options or len(expected) != len(options) or len(options) != index.count("<option value="):
        raise ValueError("Inconsistent park index")
    rows, skipped = [], []
    for card in main.split('<div class="sports-ground-card"')[1:]:
        attrs = re.match(r'\s+data-name="([^"]+)" data-suburb="([^"]+)">', card)
        if not attrs:
            raise ValueError("Unknown park")
        park, suburb = map(clean, attrs.groups())
        heading = re.search(r"<h3>([^<]+)</h3>", card)
        if (not park or not suburb or "\ufffd" in park + suburb or (park, suburb) not in expected or not heading
                or clean(heading[1]) != f"{park}, {suburb}"):
            raise ValueError("Park name or suburb mismatch")
        expected.remove((park, suburb))
        fields = re.split(r'(?=<div class="play-area")', card)[1:]
        if not fields or len(fields) != card.count('class="play-area"'):
            raise ValueError("Empty or incomplete park listing")
        names = []
        for item in fields:
            label = re.search(r'<div class="play-area-name">([^<]*)</div>', item)
            names.append(clean(label[1]) if label else "")
        counts = Counter(names)
        for i, (item, name) in enumerate(zip(fields, names), 1):
            match = FIELD.match(item)
            if (not match or not name or "\ufffd" in name or counts[name] != 1
                    or clean(match[1]) != name or match[2] != match[4] or match[2] != clean(match[5]).lower()):
                attr = re.search(r'data-name="([^"]+)"', item)
                fallback = clean(attr[1]) if attr else f"field {i}"
                skipped.append(f"{park}, {suburb} / {name or fallback}")
                continue
            visible = match[5]
            rows.append(dict(park=park, suburb=suburb, field=name, published_label=clean(visible)))
    if expected or not rows or main.count('class="play-area-name"') > len(rows) + len(skipped):
        raise ValueError("Incomplete park or field list")
    return rows, stamp, notices, skipped, len(options)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--place", help="Part of a park or suburb name")
    parser.add_argument("--field", help="Part of a field label or sport")
    parser.add_argument("--label", choices=("open", "closed"), type=str.lower, help="As published on the board")
    parser.add_argument("--json", action="store_true")
    url = BOARD
    try:
        args = parser.parse_args(argv)
        if any(s is not None and not fold(s.strip()) for s in (args.place, args.field)):
            raise Invalid("Supply nonblank filters")
        place, field = [fold((s or "").strip()) for s in (args.place, args.field)]
        raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["www.kapiticoast.govt.nz"], timeout=14,
                                           max_bytes=800000, expect_json=False)
        if final != url:
            raise ValueError("Redirected sports ground board")
        now = datetime.now(NZ)
        listed, stamp, notices, skipped, parks = parse(raw.decode("utf-8", "replace"), now)
        rows = [r for r in listed if (place in fold(r["park"]) or place in fold(r["suburb"]))
                and field in fold(r["field"]) and (not args.label or args.label == r["published_label"].lower())]
        if not rows and skipped:
            raise ValueError(f"Cannot verify matches. Skipped {len(skipped)}: {', '.join(skipped)}")
        if not rows:
            raise Invalid("No matching published labels. Current access unknown.")
        warning = NOTE
        if stamp.date() < now.date():
            warning = "Stale board from a previous NZ day. " + warning
        meta = provenance(url, OWNER, latest_data=stamp.isoformat())
        meta.update(listed=len(listed) + len(skipped), returned=len(rows), parks=parks,
                    paging_complete=True, partial=bool(skipped), warning=warning, time_zone="Pacific/Auckland",
                    skipped_count=len(skipped), skipped=skipped, page_notices=notices,
                    page_notice_headings=[n["heading"] for n in notices])
        result = result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        msg = str(exc) if code != 6 else f"Cannot verify sports ground board: {exc}"
        result = error_envelope(code, msg, provenance(url, OWNER), retry_after=getattr(exc, "retry_after", None))

    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], url, file=sys.stderr)
    else:
        print(f"{OWNER} | {url} | retrieved {meta['retrieved_at']} | {len(rows)}/{meta['listed']} | Pacific/Auckland")
        print("Board updated", meta["latest_data"], warning)
        if skipped:
            print("Skipped", len(skipped), *skipped, sep=" | ")
        for notice in notices:
            print("Page notice", notice["heading"], notice["text"], sep=" | ")
        for r in rows:
            print(r["park"], r["suburb"], r["field"], "Label " + r["published_label"], sep=" | ")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
