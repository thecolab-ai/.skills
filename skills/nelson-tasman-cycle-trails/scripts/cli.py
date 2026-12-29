#!/usr/bin/env python3
"""Read Nelson Tasman cycle trail section cards and trust notices."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

ROOT = "https://www.heartofbiking.org.nz"
TRAILS = {"great-taste": "/tasmans-great-taste-trail/", "coppermine": "/coppermine-trail/"}
OWNER = "Nelson Tasman Cycle Trail Trust"
LICENCE = "© Nelson Tasman Cycle Trail Trust. All rights reserved."
WARNING = ("Undated section cards. Riding times are approximate, excluding stops. 'Complete' is a card label. "
           "Current conditions, accessibility and safety unknown, even without dated updates. "
           "Read all trust notices. Maps, linked content and images are not read.")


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


def trail_name(value):
    name = plain(value).removesuffix(" trail")
    return "great-taste" if name in ("great taste", "tasmans great taste") else name


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={"www.heartofbiking.org.nz"},
                                         timeout=15, max_bytes=1200000, expect_json=False)
    if final != url:
        raise ValueError("Trail page redirected")
    page = body.decode("utf-8", "replace")
    original = page
    page = re.sub(r"<!--.*?-->|<(script|style|svg)\b.*?</\1>", "", page, flags=re.S)
    if (page.count("</html>") != 1 or re.search(r"""\brel\s*=\s*(?:['"][^'"<>]*?\b)?next\b|[?&]page=\d""", page, re.I)
            or re.findall(r'<meta property="og:url" content="([^"]+)"', page) != [url]):
        raise ValueError("Incomplete, paged or mismatched trail page")
    if url.endswith("/trail-notices/") and not re.search(r'class="(?:notice|alert) grid-x"', page):
        # A stripped loader or placeholder cannot establish a blank notice board.
        if not re.search(r'<div class="trail-notices">\s*</div>\s*</article>', original):
            raise ValueError("Unrecognised trail notice panel")
    return " ".join(page.split())


def overview_notes(page):
    # Keep whole paragraphs so distances retain their start points and scope.
    region = re.search(r'<div class="read-more-content">(.*?)<span class="read-more-btn">', page)
    if not region:
        return []
    paragraphs = [clean(p) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", region[1])]
    return [p for p in paragraphs if re.search(
        r"\bdogs?\b|\d+\s*km long\b|full loop is \d|\bride time\b|\bcoastal sections\b", p, re.I)]


def sections(page, path):
    cards = re.findall(r'<a href="([^"]+)" class="nav-ride-block nav-block">(.*?)</a>', page)
    if (len(cards) != 4 or len(set(link for link, _ in cards)) != len(cards)
            or page.count("nav-ride-details") != len(cards)
            or "Approximate riding times (excluding stops)" not in clean(page)):
        raise ValueError("Incomplete section list")
    rows, skipped = [], []
    for index, (link, card) in enumerate(cards, 1):
        try:
            title, = re.findall(r"<strong>(.*?)</strong>", card)
            icons = re.findall(r'<dt><i class="fa fa-([\w-]+)"></i></dt>', card)
            if (not clean(title) or not re.fullmatch(re.escape(path) + r"[a-z0-9-]+/", link)
                    or icons != ["long-arrow-right", "clock-o", "male", "road"]):
                raise ValueError("Changed section fields")
            distance, time, grade, label = [clean(x) for x in re.findall(r"<dd>(.*?)</dd>", card)]
            if (not re.fullmatch(r"\d+(?:\.\d+)? km", distance)
                    or not re.fullmatch(r"\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)? (?:hours|minutes)", time)
                    or not grade or not label):
                raise ValueError("Missing or unexpected section value")
            rows.append(dict(section=clean(title), section_url=ROOT + link, distance=distance,
                             riding_time=time, grade=grade, road_label=label))
        except ValueError:
            titles = re.findall(r"<strong>(.*?)</strong>", card)
            label = clean(titles[0]) if len(titles) == 1 else ""
            skipped.append(label or f"Section {index}")
    if not rows:
        raise ValueError("No verifiable trail sections")
    return rows, skipped


def notices(page, url, today, headings):
    (intro, region), = re.findall(r'<h1>Trail Notices and Grades</h1> <div class="content">(.*?)</div> '
                                  r'<div class="trail-notices">(.*?)</article>', page)
    blocks = re.split(r'<div class="(?:notice|alert) grid-x">', region)[1:]
    if (not clean(intro) or (not blocks and region.strip() != "</div>")
            or len(blocks) != region.count('class="notice-content')
            or len(blocks) != region.count("<h2")):
        raise ValueError("Unrecognised trail notices")
    rows, skipped, anchors, titles = [], [], set(), []
    for block in blocks:
        (anchor, title, body), = re.findall(r'<h2 id="(trail-notice\d+)">(.*?)</h2> (.*?)</div> </div>', block)
        if anchor in anchors:
            raise ValueError("Duplicate notice")
        anchors.add(anchor)
        heading = clean(title)
        titles.append(heading)
        try:
            stamp = None
            match = re.match(r"Updated (\d+ \w+ \d{4})\b", heading)
            if match:
                day = datetime.strptime(match[1], "%d %B %Y").date()
                if day > today:
                    raise ValueError("Notice date in future")
                stamp = day.isoformat()
            image = '<div class="img-wrap">' in body
            body = re.sub(r'<div class="img-wrap">.*?</div>', "", body)
            parts = [clean(x) for x in re.findall(r"<p\b[^>]*>(.*?)</p>", body)]
            paragraphs = [p for p in parts if p]
            if (not heading or not paragraphs or len(parts) != body.count("<p")
                    or " ".join(paragraphs) != clean(body) or "<img " in body):
                raise ValueError("Unverified notice content")
            rows.append(dict(heading=heading, updated=stamp, text=paragraphs,
                             source_url=url + "#" + anchor, image_omitted=image))
        except ValueError:
            skipped.append(heading or anchor)
    if sorted(headings) != sorted(titles):
        raise ValueError("Trail overview and notice headings differ")
    if blocks and not rows:
        raise ValueError("No verifiable trail notices")
    dates = [row["updated"] for row in rows if row["updated"]]
    meta = provenance(url, OWNER, licence=LICENCE, latest_data=max(dates) if dates else None)
    meta.update(total=len(blocks) or None, returned=len(rows), paging_complete=True, introduction=clean(intro),
                skipped=skipped, skipped_count=len(skipped))
    return rows, meta


def lookup(trail):
    path = TRAILS[trail]
    url = ROOT + path
    page = fetch(url)
    rows, skipped = sections(page, path)
    meta = provenance(url, OWNER, licence=LICENCE)
    notice_url = url + "trail-notices/"
    headings = re.findall(r'<div class="notice-content [^"]*"> <h2>(.*?)</h2>', page)
    if len(headings) != page.count('class="notice-content'):
        raise ValueError("Incomplete trail overview notices")
    try:
        alerts, info = notices(fetch(notice_url), notice_url, nztime.now().date(), [clean(x) for x in headings])
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        exc.source_url = notice_url
        raise
    omitted = skipped + info["skipped"]
    meta.update(trail=trail, latest_data=None, timezone="Pacific/Auckland", total=len(rows) + len(skipped),
                returned=len(rows), paging_complete=True, warning=WARNING, notice_page=info, notices=alerts,
                partial=bool(omitted or not alerts), skipped=omitted, skipped_count=len(omitted),
                overview_notes=overview_notes(page))
    if omitted:
        meta["warning"] = f"Partial trail data. Skipped {len(omitted)}: {', '.join(omitted)}. " + WARNING
    if not alerts:
        meta["warning"] = "Trail notices unverified. Only the overview was readable. " + meta["warning"]
    return result_envelope(rows, meta)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("trail", type=trail_name, choices=TRAILS)
    parser.add_argument("--json", action="store_true")
    url, owner = ROOT, OWNER
    try:
        args = parser.parse_args(argv)
        url += TRAILS[args.trail]
        data = lookup(args.trail)
    except (ValueError, OverflowError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, InputError) else 6
        if isinstance(exc, nzfetch.FetchError):
            if isinstance(exc, nzfetch.Blocked) or exc.status == 405:
                code = 4
            elif not isinstance(exc, nzfetch.UnexpectedReply):
                code = 5
        message = f"network error: {exc}" if code in (4, 5) else f"Cannot verify trail notices: {exc}"
        if code == 4:
            message += ". The site can refuse cloud servers. Try a home connection."
        if "--json" in argv:
            print(json.dumps(error_envelope(code, message, provenance(getattr(exc, "source_url", url), owner),
                                            retry_after=getattr(exc, "retry_after", None))))
        else:
            print(message, file=sys.stderr)
        return code
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        meta = data["meta"]
        print(meta["licence"], url, "retrieved", meta["retrieved_at"])
        info = meta["notice_page"]
        print(meta["warning"])
        print(info["total"] or "Unknown number of", "notices (Pacific/Auckland)",
              info["source_url"], "retrieved", info["retrieved_at"])
        print(info["introduction"])
        for notice in meta["notices"]:
            print(notice["source_url"], notice["heading"], notice["updated"] or "date unknown")
            print(*notice["text"], sep="\n")
        for note in meta["overview_notes"]:
            print("Trust overview |", note)
        print(meta["returned"], "of", meta["total"], "sections")
        for row in data["results"]:
            print(*row.values(), sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
