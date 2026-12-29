#!/usr/bin/env python3
"""Read summer visitor information for New Plymouth's TSB Festival of Lights."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import urljoin

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
import nztime

HOST = "www.festivaloflights.nz"
SUMMER = f"https://{HOST}/summer/"
ABOUT = SUMMER + "about/"
FAQ = SUMMER + "plan-your-visit/frequently-asked-questions/"
BUS = SUMMER + "plan-your-visit/free-festival-bus/"
ACCESS = SUMMER + "plan-your-visit/accessibility/"
OWNER = "New Plymouth District Council"
CREDIT = "© TSB Festival of Lights"
QUESTIONS = {
    "hours": ("What time are the lights", ("pm", "siren")),
    "food": ("When are there going to be food trucks", ("pm", "except", "limited")),
    "dogs": ("Can I bring my dog", ("pm", "service dogs")),
    "parking": ("Where can I park", ("accessible", "Bellringer", "pm", "am")),
}
NOTE = "Published summer dates only. Page update times and live cancellations unknown."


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


def clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).split())


def read(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=12, max_bytes=500_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    page = raw.decode("utf-8", "replace")
    if (f'property="og:url" content="{url}"' not in page or "</html>" not in page
            or "\ufffd" in page or re.search(r"""\brel\s*=\s*(?:['"][^'"<>]*\bnext\b|next\b)""", page, re.I)):
        raise ValueError(f"Incomplete or unexpected festival page {url}")
    return page


def season(page):
    labels = [clean(h) for h in re.findall(r"<h2>(.*?)</h2>", page, re.S) if "LIGHTS ON" in h]
    if len(labels) != 2 or labels[0] != labels[1]:
        raise ValueError("Missing or conflicting summer dates")
    dates = re.split(r"\s*[-‐‑‒–—−]\s*", labels[0].removeprefix("LIGHTS ON "))
    start, end = [datetime.strptime(s, "%d %b %Y").date() for s in dates]
    if not 0 < (end - start).days < 100:
        raise ValueError("Unexpected summer date range")
    return start, end


def section(page, prefix):
    # The mobile and desktop layouts publish the same sections.
    blocks = re.findall(r'<h2>(.*?)</h2>\s*<div class="text-block [^"]+">(.*?)</div>', page, re.S)
    copies = []
    for heading, block in blocks:
        if (plain(clean(heading)).startswith(plain(prefix)) if prefix else not clean(heading)):
            if block.count("<p>") != block.count("</p>"):
                raise ValueError("Incomplete paragraphs")
            # The bus map button sits outside the paragraphs. Other text
            # outside them could be a condition we would silently drop.
            outside = re.sub(r"<p>.*?</p>", "", block, flags=re.S)
            outside = re.sub(r'<a href="/media/[^"]+\.pdf"[^>]*>(?:<strong>)?Map(?:</strong>)?</a>', "", outside)
            if clean(outside):
                raise ValueError("Unexpected text outside paragraphs")
            parts = [clean(p) for p in re.findall(r"<p>(.*?)</p>", block, re.S) if clean(p)]
            links = [urljoin(SUMMER, href) for href in re.findall(r'href="(/media/[^"]+\.pdf)"', block)]
            copies.append((parts, links))
    if len(copies) != 2 or copies[0] != copies[1] or not copies[0][0]:
        raise ValueError("Missing or inconsistent sections")
    return copies[0]


def service_hours(line, dates):
    period, _, hours = line.partition("|")
    clock = r"(1[0-2]|0?[1-9])(?:[.:]([0-5]\d))?\s*pm"
    match = re.fullmatch(r"\s*Time:\s*" + clock + r"\s*[-‐‑‒–—−]\s*" + clock, hours, re.I)
    if plain(period) != plain(dates) or not match:
        return False
    h1, m1, h2, m2 = map(int, match.groups("0"))
    return (h1 % 12, m1) < (h2 % 12, m2)


def accessibility(page, start, end, skipped):
    dates = " – ".join(f"{d.day} {d:%b}" for d in (start, end))
    # These conditions cover all three mobility services.
    general = "Getting Around the Park"
    parts, maps = section(page, general)
    text = plain(" ".join(parts))
    if not all(word in text for word in ("gradient", "christmas day", "wheelchairs", "scooters", "transport")):
        raise ValueError("Incomplete accessibility conditions")
    details = [general, *parts]
    services = {
        "Wheelchairs": ("free of charge", "Festival Hub", "bookings are essential"),
        "Mobility Scooters": ("free of charge", "Fernery", "bookings are essential"),
        "Accessible Transport from TSB Stadium": ("buggy", "mobility assistance", "no booking"),
    }
    sections = {**services, "Parking": ("Fillis Street", "TSB Stadium"), "Audio Descriptions": ("QR code",)}
    verified_services = 0
    for heading, checks in sections.items():
        try:
            parts, links = section(page, heading)
            text = plain(" ".join(parts))
            if not all(plain(word) in text for word in checks):
                raise ValueError("Incomplete details")
            if heading in services:
                if not service_hours(parts[0], dates):
                    raise ValueError("Unverified dates or times")
                verified_services += 1
            details.extend([heading, *parts])
            maps.extend(links)
        except ValueError as exc:
            skipped.append(f"accessibility / {heading}: {exc}")
    if not verified_services:
        raise ValueError("No verified mobility service for this season")
    return dict(topic="accessibility", source_url=ACCESS, details=details, maps=maps)


def topic_row(topic, page, start, end):
    if topic == "cost":
        parts, _ = section(page, "LIGHTS ON ")
        admission = [p for p in parts if p.startswith("Free to attend,")]
        if "Pukekura Park" not in parts[0] or len(admission) != 1:
            raise ValueError("Unverified admission or venue")
        return dict(topic=topic, source_url=ABOUT, details=["Pukekura Park", admission[0]], maps=[])
    if topic == "bus":
        dates = " – ".join(f"{d.day} {d:%B}" for d in (start, end))
        parts, links = section(page, "")
        if not plain(parts[0]).startswith(plain(dates) + " "):
            raise ValueError("Free bus dates differ from summer dates")
        for heading in ("Want an easy park", "Two hours of free parking"):
            more, maps = section(page, heading)
            parts.extend(more)
            links.extend(maps)
        checks = ("except public holidays", "first departure", "last departure", "first two hours", "minutes")
    else:
        prefix, checks = QUESTIONS[topic]
        parts, links = section(page, prefix)
        if topic == "food" and not any(str(d.year) in " ".join(parts) for d in (start, end)):
            raise ValueError("Unverified food truck season")
    text = " ".join(parts).lower()
    if any(check.lower() not in text for check in checks) or not re.search(r"\dpm", text):
        raise ValueError("Missing times or qualifications")
    return dict(topic=topic, source_url=BUS if topic == "bus" else FAQ, details=parts, maps=links)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--topic", type=plain, choices=[*QUESTIONS, "bus", "cost", "accessibility"])
    parser.add_argument("--json", action="store_true")
    meta = provenance(ABOUT, OWNER, licence=CREDIT)
    try:
        args = parser.parse_args(argv)
        about = read(ABOUT)
        start, end = season(about)
        today = nztime.now().date()
        meta.update(latest_data=end.isoformat(), season_start=start.isoformat(), season_end=end.isoformat(),
                    local_date=today.isoformat(), season_ended=today > end, timezone="Pacific/Auckland",
                    currency="NZD", warning=NOTE)
        requested = [args.topic] if args.topic else [*QUESTIONS, "bus"]
        rows, skipped = [], []
        sources = {"bus": BUS, "accessibility": ACCESS, "cost": ABOUT}
        for url in (FAQ, BUS, ABOUT, ACCESS):
            topics = [t for t in requested if sources.get(t, FAQ) == url]
            if not topics:
                continue
            page = about if url == ABOUT else read(url)
            for topic in topics:
                try:
                    if topic == "accessibility":
                        rows.append(accessibility(page, start, end, skipped))
                    else:
                        rows.append(topic_row(topic, page, start, end))
                except ValueError as exc:
                    skipped.append(f"{topic}: {exc}")
        meta.update(returned=len(rows), total=len(requested), skipped=skipped, skipped_count=len(skipped),
                    partial=bool(skipped), paging_complete=True)
        if not rows:
            raise ValueError("Cannot verify " + ", ".join(skipped))
        return result_envelope(rows, meta)
    except (ValueError, nzfetch.FetchError) as exc:
        code = 2 if isinstance(exc, Invalid) else 6
        if isinstance(exc, nzfetch.FetchError):
            code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(ABOUT, m["retrieved_at"], data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, ABOUT, "retrieved", m["retrieved_at"])
        print(m["season_start"], "to", m["season_end"], m["timezone"], "NZD", NOTE)
        if m["season_ended"]:
            print("Season ended. Next season unknown.")
        print(m["returned"], "of", m["total"], "requested topics on unpaged sources.")
        for issue in m["skipped"]:
            print("Partial. Skipped", issue)
        for row in data["results"]:
            print(row["topic"], row["source_url"])
            print(*row["details"], *row["maps"], sep="\n")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
