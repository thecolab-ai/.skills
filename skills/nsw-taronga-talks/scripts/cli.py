#!/usr/bin/env python3
"""Read Taronga keeper activity timetables and printed exceptions."""
import html
import unicodedata
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Taronga Conservation Society Australia"
BASE = "https://www.taronga.org.au"
PATHS = {"sydney": "/sydney-zoo/whats-on/keeper-talks",
         "dubbo": "/dubbo-zoo/encounters-and-experiences/keeper-activities"}
SHOWS = ("Seals for the Wild", "Free Flight Birds")
CREDIT = "© Taronga.org.au. No open licence identified."
WARNING = ("Undated local timetables only. Update date, cancellations and individual sessions unknown. "
           "Keep restrictions and presentation notes with times.")
HOUR = r"(?:1[0-2]|[1-9])(?:[.:][0-5][0-9])?"
TIME = rf"(?:{HOUR}(?:am|pm)?\s*[-‐‑‒–—−]\s*)?{HOUR}(?:am|pm)"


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
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", text)).split())


def presentation(page, name):
    paragraph, = re.findall(r'<h3\b[^>]*>' + re.escape(name) + r'</h3><p[^>]*>(.*?)</p>', page, re.S)
    first, = re.findall(r"^<strong>([^<]+)</strong><br\s*/><em>([^<]+)</em><br\s*/><br\s*/>", paragraph)
    times, condition = map(clean, first)
    if not times or not condition:
        raise ValueError("Missing presentation schedule or condition")
    return dict(times=times, condition=condition)


def session(block):
    cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
    if len(cells) != 2 or block.count("<td") != 2 or re.search(r"<th\b|(?:row|col)span", block, re.I):
        raise ValueError("Changed timetable columns")
    left, right = cells
    time, = re.findall(r"<strong>([^<]+)</strong>", left)
    (path, ref), = re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', left)
    time, ref = clean(time), clean(ref)
    link = urljoin(BASE, unescape(path))
    if (clean(left) != f"{time} {ref}" or not re.fullmatch(TIME, time)
            or not re.fullmatch(r"Map ref\.? (?:\d+[A-Z]|[A-Z]\d+)", ref)
            or not link.startswith((BASE + "/", "https://taronga.org.au/"))):
        raise ValueError("Unknown time or map reference")
    activity, *notes = [clean(piece) for piece in re.split(r"<br\s*/?>", right)]
    if not activity or len(notes) > 1 or not all(notes):
        raise ValueError("Unknown activity or restriction")
    return dict(time=time, activity=activity, restriction=notes[0] if notes else None,
                map_reference=ref, map_url=link)


def activity_cards(page):
    cards = []
    for title, body in re.findall(r"<h3\b[^>]*>([^<]+)</h3>\s*<p[^>]*>(.*?)</p>", page, re.S):
        name = clean(title)
        if not plain(name).endswith(("keeper talk", "feed")):
            continue
        schedule = re.match(r"<strong>(.*?)</strong>", body, re.S)
        key = plain(name)
        # One Sydney card misspells the species in its heading but names it in the text.
        if key == "cabybara keeper talk" and "capybara" in plain(clean(body)):
            key = "capybara keeper talk"
        cards.append((key, dict(name=name, schedule=clean(schedule[1]) if schedule else None)))
    return cards


def parse(page, zoo, skipped=None):
    canonical = BASE + PATHS[zoo]
    if (re.findall(r'<link rel="canonical" href="([^"]*)"', page) != [canonical] or "</html>" not in page
            or re.search(r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?next[\s"']|next[\s>])""", page, re.I)
            or "\ufffd" in page):
        raise ValueError("Wrong or incomplete activity page")
    # Decode just the JSON string for the public timetable accordion.
    start, = re.finditer(r'"View the timetable",\s*"content":\s*"', page)
    table, _ = json.JSONDecoder().raw_decode(page, start.end() - 1)
    if not re.fullmatch(r"<table\b[^>]*>\s*<tbody>.*</tbody>\s*</table>", table, re.S):
        raise ValueError("Missing or incomplete timetable")
    blocks = re.findall(r"<tr\b[^>]*>(.*?)</tr>", table, re.S)
    if not blocks or len(blocks) != table.count("<tr") or len(blocks) != table.count("</tr>"):
        raise ValueError("Inconsistent timetable rows")
    if re.search(r"<t[dh]\b", re.sub(r"<tr\b[^>]*>.*?</tr>", "", table, flags=re.S)):
        raise ValueError("Cells outside timetable rows")
    if zoo == "sydney" and not clean(blocks[0]):
        blocks.pop(0)
    if skipped is None:
        skipped = []
    candidates = []
    counts = Counter()
    for pos, block in enumerate(blocks, 1):
        try:
            row = session(block)
        except ValueError as exc:
            cells = re.findall(r"<td\b[^>]*>(.*?)</td>", block, re.S)
            label = clean(cells[1].split("<br")[0]) if len(cells) >= 2 else clean(block)
            skipped.append(dict(position=pos, activity=label or None, reason=str(exc)))
            continue
        key = (row["activity"], row["time"])
        counts[key] += 1
        candidates.append((pos, key, row))
    cards = activity_cards(page)
    shows = SHOWS if zoo == "sydney" else ()
    if not set(shows) <= {key[0] for key in counts} | {r["activity"] for r in skipped}:
        raise ValueError("Missing presentation rows")
    rows = []
    for pos, key, row in candidates:
        name = row["activity"]
        try:
            if counts[key] > 1:
                raise ValueError("Repeated timetable entry")
            row["presentation"] = presentation(page, name) if name in shows else None
        except ValueError as exc:
            skipped.append(dict(position=pos, activity=name, reason=str(exc)))
            continue
        matches = [card for title, card in cards if (" " + title).endswith(" " + plain(name))]
        row["activity_card"] = matches[0] if len(matches) == 1 else None
        rows.append(row)
    if not rows:
        raise ValueError(f"No verified timetable rows. Skipped {len(skipped)}: {skipped}")
    return rows


def fetch(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.taronga.org.au"}, timeout=15, max_bytes=800000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8", "replace")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("zoo", choices=PATHS)
    parser.add_argument("--activity", help="part of an activity name or exact map grid reference")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url += PATHS[args.zoo]
        query = plain(args.activity)
        if args.activity is not None and not query:
            raise Invalid("Enter a nonblank activity")
        page = fetch(url)
        skipped = []
        rows = parse(page, args.zoo, skipped)
        selected = [r for r in rows if query in plain(r["activity"])
                    or query == plain(r["map_reference"].split()[-1])
                    or (r["activity_card"] and query in plain(r["activity_card"]["name"]))]
        if not selected:
            if skipped:
                raise ValueError(f"Cannot verify match. Skipped {len(skipped)}: {skipped}")
            raise Invalid("No matching activity in this timetable")
        meta = provenance(url, OWNER, licence=CREDIT)
        meta.update(zoo=args.zoo, total=len(rows) + len(skipped), returned=len(selected), paging_complete=True,
                    partial=bool(skipped), skipped_count=len(skipped), skipped=skipped,
                    timezone="Australia/Sydney", warning=WARNING)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, f"Timetable unavailable. {exc}", provenance(url, OWNER), retry_after=exc.retry_after)
    except (ValueError, IndexError) as exc:
        return error_envelope(6, f"Cannot verify Taronga timetable. {exc}", provenance(url, OWNER))


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"], CREDIT)
        print(m["returned"], "of", m["total"], "timetable rows", m["timezone"], m["warning"])
        if m["partial"]:
            print("Partial timetable. Skipped", m["skipped_count"])
            for skip in m["skipped"]:
                print("  Row", skip["position"], skip["activity"] or "unnamed activity", skip["reason"])
        for row in data["results"]:
            print(row["time"], row["activity"], row["restriction"] or "No table restriction shown",
                  row["map_reference"], row["map_url"], sep=" | ")
            if card := row["activity_card"]:
                print("  Activity card", card["name"], card["schedule"] or "")
            if show := row["presentation"]:
                print(show["times"], show["condition"], sep=" | ")
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
