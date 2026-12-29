#!/usr/bin/env python3
"""Read the Prices panel at one Hamilton Pools centre."""
import html
import unicodedata
import argparse
from collections import Counter
from html import unescape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

HOST = "www.hamiltonpools.co.nz"
BASE = "https://" + HOST
OWNER = "Hamilton City Council"
CENTRES = {"waterworld": "Waterworld", "gallagher": "Gallagher Aquatic Centre"}
SECTIONS = {
    "waterworld": ("Casual Entry", "Add Ons With Entry", "Family Day Passes", "Swimming Concessions",
                   "Hydrotherapy Pool Concession", "Casual Gym & Group Fitness Concessions"),
    "gallagher": ("Casual Entry Fees", "Add Ons With Entry", "Swimming Concessions",
                  "Casual Aqua & Group Fitness Concessions"),
}
NOTE = ("Undated price list. Quote conditions with the price. Duplicate labels leave the charge uncertain. "
        "Price labels with times do not establish opening hours or availability.")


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


def url_for(centre):
    return BASE + "/facilities/" + CENTRES[centre].lower().replace(" ", "-")


def clean(text):
    return " ".join(unescape(text).split())


CONDITION = re.compile(r"^\*\s*Concessionary - |valid for .+ from the date|tall to use the hydroslide", re.I)


def section(body, skipped):
    heading, = re.findall(r"<h3 [^>]+>([^<]+)</h3>", body)
    contents, = re.findall(r'<div class="gym-class__content">(.*?)</div>', body, re.S)
    if body.count("<p") != contents.count("<p>") or body.count("<span") != contents.count("<span>"):
        raise ValueError("Unrecognised pricing markup")
    entries, notes, labels = [], [], Counter()
    heading = clean(heading)
    while contents.strip():
        # Keep each price attached to its own paragraph, even if a span is missing.
        row = re.match(r"\s*<p><strong>([^<]*)</strong>([^<]*)</p>(?:\s*<span>([^<]*)</span>)?", contents)
        if row and (row[3] is not None or not CONDITION.search(clean(row[1]))):
            if notes:
                raise ValueError("Unexpected note before price")
            title, detail, price = (clean(part or "") for part in row.groups())
            label = (title + " " + detail).strip()
            labels[plain(label)] += 1
            contents = contents[row.end():]
            if (not title or "\ufffd" in label
                    or not re.fullmatch(r"Free|\$?\d+(?:\.\d{2})?", price, re.I)):
                skipped.append(f"{heading} / {label or 'row ' + str(sum(labels.values()))}")
                continue
            notice = None
            if price[0].isdigit():
                notice = "No currency symbol printed. Confirm unit with venue."
            entries.append(dict(label=label, price_display=price, unit_note=notice))
            continue
        note = re.match(r"\s*<p>(?:([^<]+)|<(span|strong)>([^<]+)</\2>)</p>", contents)
        if not note:
            raise ValueError("Unpaired price label or changed note")
        line = clean(note[1] or note[3])
        if line:
            if "\ufffd" in line or not CONDITION.search(line):
                raise ValueError("Unknown note or missing charge")
            notes.append(line)
        contents = contents[note.end():]
    if not labels or not heading:
        raise ValueError("Missing pricing group")
    joined = " ".join(notes).casefold()
    if any("*" in r["label"] for r in entries) and not ("concessionary" in joined and "required" in joined):
        raise ValueError("Missing concession terms")
    if "Concession" in heading and "valid for" not in joined:
        raise ValueError("Missing pass validity")
    if any("hydroslide" in r["label"].lower() for r in entries) and "Add Ons" in heading and "tall" not in joined:
        raise ValueError("Missing height note")
    for item in entries:
        item["ambiguous"] = labels[plain(item["label"])] > 1
    return dict(section=clean(heading), prices=entries, notes=notes)


def parse(page, centre, skipped=None):
    if skipped is None:
        skipped = []
    if (not page.rstrip().endswith("</html>") or page.count("</main>") != 1
            or re.findall(r'<link rel="canonical" href="([^"]+)"', page) != [url_for(centre)]
            or f"<title>{CENTRES[centre]} | Hamilton Pools</title>" not in page
            or re.search(r"""rel\s*=\s*['"]?next\b""", page, re.I)):
        raise ValueError("Unexpected centre or incomplete response")
    panel, = re.findall(r'<article class="row clearfix pricing__wrapper" id="prices">(.*?)</article>', page, re.S)
    boxes = re.findall(r'<section class="gym-class__box" aria-expanded="false">(.*?)</section>', panel, re.S)
    if (panel.count("gym-class--pricing") != len(boxes) or panel.count("<section") != len(boxes)
            or not re.search(r'<div class="pricing__intro">\s*</div>', panel)
            or panel.count("<p") != sum(box.count("<p") for box in boxes)
            or panel.count("<span") != sum(box.count("<span") for box in boxes)):
        raise ValueError("Price sections incomplete or new context")
    groups = [section(box, skipped) for box in boxes]
    if tuple(g["section"] for g in groups) != SECTIONS[centre]:
        raise ValueError("Missing or unexpected price sections")
    return groups


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, max_bytes=1_000_000, allowed_hosts={HOST}, timeout=18, expect_json=False)
    if urlsplit(final.rstrip("/")) != urlsplit(url):
        raise ValueError("Redirect changed the requested centre")
    return body.decode("utf-8", "replace")


def matches(group, price, term):
    label = plain(price["label"])
    # The Waterworld panel spells its standalone add-on "Inflatble".
    if term in plain(group["section"]) or term in label or term in label.replace("inflatble", "inflatable"):
        return True
    for note in group["notes"]:
        condition = plain(note)
        if term not in condition:
            continue
        if note.startswith("*"):
            if "*" in label or "concessionary" in label:
                return True
        elif "hydroslide" in condition:
            if "hydroslide" in label:
                return True
        elif "concession cards" in condition or "hydrotherapy concession" in condition:
            # Mixed sections also list single entries, trials and monthly passes.
            if re.search(r"\b\d+ (?:visits|concessions)\b", label):
                return True
        else:
            return True
    return False


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("centre", choices=CENTRES, type=plain)
    parser.add_argument("--search", help="Phrase in a section, price label or condition")
    parser.add_argument("--json", action="store_true")
    url = BASE
    try:
        args = parser.parse_args(argv)
        url = url_for(args.centre)
        term = plain(args.search)
        if args.search is not None and not term:
            raise Invalid("Enter a nonempty phrase")
        skipped = []
        groups = parse(fetch_page(url), args.centre, skipped)
        total = sum(len(g["prices"]) for g in groups)
        results = []
        for g in groups:
            hits = [p for p in g["prices"] if matches(g, p, term)]
            if hits:
                results.append({**g, "prices": hits})
        if not results:
            if skipped:
                raise ValueError("Unreadable prices may match")
            raise Invalid("No matching price label, section or condition. Try omitting --search.")
        meta = provenance(url, OWNER, licence="© Hamilton City Council. All rights reserved.")
        meta.update(centre=CENTRES[args.centre], latest_data=None, zone="Pacific/Auckland",
                    units="$ means NZD. Preserve the printed price and any unit warning.",
                    note=NOTE, total=total + len(skipped), partial=bool(skipped),
                    skipped=skipped, skipped_count=len(skipped),
                    returned=sum(len(g["prices"]) for g in results), paging_complete=True)
        return result_envelope(results, meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"Network error: {exc}",
                              provenance(url, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        message = str(exc) if isinstance(exc, Invalid) else "Cannot confirm centre, prices or conditions. Check the source."
        return error_envelope(2 if isinstance(exc, Invalid) else 6, message, provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = run(argv)
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        meta = data["meta"]
        print("{centre} | {licence} | {source_url} | {retrieved_at}".format(**meta))
        print("{returned} of {total} prices. {units} {zone}".format(**meta), NOTE)
        if meta["partial"]:
            print("Partial. Skipped", meta["skipped_count"], *meta["skipped"], sep=" | ")
        for group in data["results"]:
            print(group["section"])
            for p in group["prices"]:
                print(p["label"], p["price_display"], p["unit_note"] or "",
                      "Duplicate label, charge uncertain" if p["ambiguous"] else "")
            for note in group["notes"]:
                print(note)
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
