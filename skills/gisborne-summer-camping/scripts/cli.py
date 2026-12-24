#!/usr/bin/env python3
"""Read Gisborne summer camping directory labels and district permit rules."""
import argparse
import unicodedata
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import empty_page  # noqa: E402
import nzfetch  # noqa: E402
import nztime  # noqa: E402

OWNER = "Gisborne District Council"
SOURCE = "https://www.gdc.govt.nz/recreation/camping/summer-camping"
CREDIT = "© Gisborne District Council. No commercial exploitation."
NOTE = ("Published summer camping labels only. The directory can be stale. Current access, site-specific "
        "conditions, day visits, safety, permit availability and vacancies are unknown. See individual links.")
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


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split()).replace(" .", ".")


def section(page, component, required):
    body, = re.findall(r'<div id="' + component + r'_\d+">\s*(.*?)</div>', page, re.S)
    blocks = re.findall(r"<(h[24]|p|li)\b[^>]*>(.*?)</\1>", body, re.S)
    lines = [text(s) for _, s in blocks if text(s)]
    if (" ".join(lines) != text(body) or not all(key in text(body) for key in required)
            or len(blocks) != len(re.findall(r"<(?:h[24]|p|li)\b", body))):
        raise ValueError(f"Incomplete {component} wording")
    return lines


def parse(page, today):
    if "</html>" not in page or "\ufffd" in page:
        raise ValueError("Incomplete or paginated camping directory")
    empty_page.no_next_page(page)
    stamp, = re.findall(r'<meta name="dcterms.modified"\s+content="([^"]+)"', page)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if modified.tzinfo is None or modified.date() > today:
        raise ValueError("Undated or future camping directory")
    notice = NOTE
    if (5 <= today.month <= 9 or (today.month == 10 and today.day < 20)
            or modified.date() < today.replace(year=today.year - (today.month < 5), month=10, day=1)):
        notice += " Outside summer or old listing from before this season. Access unknown."
    season, = re.findall(r'<div id="component_\d+">\s*<p>(Camping is .*?)</div>', page, re.S)
    details = dict(season=text(season), permit=section(page, "permit", ["permit online", "Permit requirements",
                   "electrical certificate", "chemical toilet", "No refunds"]),
                   rules=section(page, "what_you_need", ["Campsite rules", "2.5m", "Open fires", "10m"]),
                   period=section(page, "camping_sites", ["Summer camping sites", "Labour Weekend", "30 April"]))
    if "30 April" not in details["season"] or "valid permit" not in details["season"]:
        raise ValueError("Season statement changed")
    area, = re.findall(r"<h2>Summer camping sites</h2>.*?<section class=\"smp-detail-cards[^>]*>(.*?)</section>",
                       page, re.S)
    cards = re.findall(r'<a href="([^"]+)" class="card">(.*?)</a>', area, re.S)
    nav = re.findall(r'<a href="(' + re.escape(SOURCE) + r'/[a-z0-9-]+)"><span>([^<]+)</span></a>', page)
    urls = {href: text(name) for href, name in nav}
    if (not cards or len(cards) != area.count('class="card"') or len(cards) != len(urls)
            or {href for href, _ in cards} != set(urls)):
        raise ValueError("Campsite cards and navigation disagree")
    rows, skipped = [], []
    for href, body in cards:
        titles = re.findall(r'<h5 class="card-title">(.*?)</h5>', body, re.S)
        labels = re.findall(r'<p class="card-description">(.*?)</p>', body, re.S)
        name = urls[href]
        if (len(titles) != 1 or len(labels) != 1 or not name or text(titles[0]) != name
                or not text(labels[0]) or text(body) != name + " " + text(labels[0])):
            skipped.append(name or href)
            continue
        rows.append(dict(site=name, camping_label=text(labels[0]), url=href))
    if not rows:
        raise ValueError("No verifiable summer camping labels")
    details["notice"] = notice
    return rows, skipped, stamp, details


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--site", help="substring of site name")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(args.site or "")
        if args.site is not None and not term:
            raise Invalid("Supply text or omit --site")
        page = nzfetch.fetch_text(SOURCE, allowed_hosts={"www.gdc.govt.nz"}, timeout=15, max_bytes=1500000, same_page=True)
        today = nztime.now().date()
        rows, skipped, stamp, details = parse(page, today)
        matches = [r for r in rows if term in plain(r["site"])]
        if not matches:
            if skipped:
                raise ValueError(f"No verified match. Skipped {skipped}")
            raise Invalid("No matching summer camping site. Access unknown.")
        meta = provenance(SOURCE, OWNER, licence=CREDIT, latest_data=stamp)
        meta.update(total=len(rows) + len(skipped), returned=len(matches), paging_complete=True,
                    partial=bool(skipped), skipped=skipped, skipped_count=len(skipped), **details,
                    timezone="Pacific/Auckland", local_date=today.isoformat())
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
    else:
        print(CREDIT, SOURCE, "retrieved", m["retrieved_at"])
        print("{returned} of {total} cards | one page | modified {latest_data} | Pacific/Auckland".format(**m))
        print(m["notice"], m["season"], *m["period"], sep="\n")
        if m["partial"]:
            print("PARTIAL. Skipped", m["skipped_count"], *m["skipped"])
        for row in data["results"]:
            print("{site} | summer camping label: {camping_label} | {url}".format(**row))
        print(*m["permit"], *m["rules"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
