#!/usr/bin/env python3
"""Read Brisbane City Council dog registration or impounded pet fees."""
import argparse
import html
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import unicodedata

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Brisbane City Council"
HOST = "www.brisbane.qld.gov.au"
BASE = "https://www.brisbane.qld.gov.au/animals-and-pets/"
URL = {"registration": BASE + "animal-registration-and-permits/register-your-pet",
       "impound": BASE + "lost-and-found-animals/impounded-animals"}
CREDIT = "© Brisbane City Council 2016, CC BY 4.0 with exclusions. Selected and reformatted."
RELEASE = "Animal rehoming centre release fees"
CHIP = "Animal rehoming centre microchipping fees"
ADOPTED = "Desexed dogs adopted through an approved facility, first year"
STANDARD = ("Microchipped or wearing an ID tag (released on the first day)",
            "Not microchipped or wearing ID tags (released on the first day)",
            "Fee for every subsequent day")
SCHEDULES = {
    "registration": {
        "Desexed dog registration": {"": ("Desexed dogs, first year", ADOPTED,
                                           "Desexed dogs, subsequent years, annual renewal fee")},
        "Non-desexed dog registration": {"": ("Non-desexed dogs, first year",
                                               "Non-desexed dogs, subsequent years, annual renewal fee")},
        "For members of Dogs Queensland or the Queensland Racing Integrity Commission":
            {"": ("First year fees", "Subsequent years, annual renewal fee")},
    },
    "impound": {
        RELEASE: {"Dogs": STANDARD, "Seized or declared dangerous dogs":
                  ("Released on the first day", "Fee for every subsequent day"), "Cats": STANDARD},
        CHIP: {"": ("Dog", "Cat")},
    },
}
CONDITIONS = {
    "registration": {
        "Fees and concessions for dog registration": ("pension", "% discount", "No registration fees",
            "government entity dogs", "assistance dogs", "Only applies", "approved training service providers"),
        "Note Different fees apply": ("regulated dogs",),
        "Association concessions for registration fees": ("current member", "don’t apply to regulated dogs"),
    },
    "impound": {"Your animal must:": ("not have been impounded", "not be declared dangerous or menacing",
                                     "provide identification", "pay required fees", "register your dog",
                                     "microchip your cat or dog", "fine")},
}
# Supplementary registration terms live outside the price tables. Keep the
# full paragraph with its qualifications, never a detached percentage.
REGISTRATION_TERMS = {
    "Dog registrations are valid for": ("renewed",),
    "Regardless of when you pay": ("original renewal",),
    "If you lose or damage your tag": ("charge", "current registrations"),
    "If your dog passes away": ("refund", "registration fee", "renewal date"),
    "No, you don’t need to register your cat": ("brisbane", "permit"),
}
UNSAFE = re.compile(r'<(?:s|strike|del)\b|\bhidden\b|display\s*:\s*none|line-through|\ufffd', re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def fetch_text(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=18, max_bytes=1_000_000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Unexpected redirect away from the requested source")
    return body.decode("utf-8")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def clean(raw):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", raw)).split())


def matching_label(value, labels):
    return next((label for label in labels if plain(value) == plain(label)), None)


def table_rows(body, title, groups, stamp, skipped):
    header = {RELEASE: ["Animal/service", "Fee"], CHIP: ["Animal", "Fee"]}.get(title, ["Fee type", "Fee amount"])
    table = re.findall(r"<table\b.*?</table>", body, re.S)
    if len(table) != 1:
        raise ValueError(f"Missing or duplicate table for {title}")
    rows = re.findall(r"<tr\b.*?</tr>", table[0], re.S)
    if (not rows or len(rows) != len(re.findall(r"<tr\b", table[0]))
            or [clean(x) for x in re.findall(r"<th\b.*?</th>", rows[0], re.S)] != header
            or UNSAFE.search(re.sub(r"<tr\b.*?</tr>", "", body, flags=re.S) + rows[0])):
        raise ValueError(f"Changed table for {title}")
    group = ""
    found = {}
    seen_groups = []
    for pos, raw in enumerate(rows[1:], 1):
        cells = re.findall(r"<td\b.*?</td>", raw, re.S)
        if title == RELEASE and ('colspan' in raw or matching_label(clean(raw), groups)):
            group = matching_label(clean(raw), groups)
            if group not in groups or UNSAFE.search(raw) or len(cells) != 1:
                raise ValueError("Unrecognised release group")
            seen_groups.append(group)
            continue
        label = clean(cells[0]) if cells else ""
        known = matching_label(label, groups.get(group, ()))
        if known is None:
            skipped.append(f"{title} row {pos} {group} {label or 'unknown'}")
            continue
        found.setdefault((group, known), []).append((raw, cells))
    if title == RELEASE and seen_groups != list(groups):
        raise ValueError("Missing or reordered release groups")
    for group, labels in groups.items():
        for label in labels:
            matches = found.get((group, label), [])
            raw, cells = matches[0] if len(matches) == 1 else ("", [])
            amount = clean(cells[1]) if len(cells) == 2 else ""
            published = clean(cells[0]) if cells else ""
            tip = re.findall(r'data-tippy-content="([^"]+)"', raw)
            if (not re.fullmatch(r"\$[0-9]+\.[0-9]{2}", amount) or UNSAFE.search(raw)
                    or clean(raw).replace(" ", "") != (published + amount).replace(" ", "")
                    or (label == ADOPTED and (len(tip) != 1 or "RSPCA" not in tip[0]))):
                skipped.append(" / ".join(filter(None, (title, group, label))))
                continue
            yield dict(table=title, group=group or None, fee=published, amount_aud=amount[1:],
                       note=" ".join(map(clean, tip)) or None, modified_utc=stamp)


def parse(page, topic, now):
    page = re.sub(r"<!--.*?-->", "", page, flags=re.S)
    if "<!--" in page:
        raise ValueError("Unclosed HTML comment")
    canonical = sum(page.count(f'<link rel="canonical" href="{URL[topic]}{slash}">') for slash in ("", "/"))
    if (canonical != 1 or "</html>" not in page
            or re.search(
                    r"""\bhref\s*=\s*["']?[^"'<>\s]*(?:\?|&(?:amp;)?)page=\d+|"""
                    r"""\brel\s*=\s*(?:["'](?:[^"']*\s)?)?next(?=["'\s/>])""", page, re.I)):
        raise ValueError("Incomplete or unexpected council page")
    notes, seen, skipped, fees = [], [], [], []
    tables = SCHEDULES[topic]
    conditions = CONDITIONS[topic]
    blocks = re.finditer(r'<div ([^>]+)class="cmp-text">(.*?)</div>|<div class="cmp-teaser__description">(.*?)</div>', page, re.S)
    for match in blocks:
        body = match[2] or match[3] or ""
        # Keep the entire component, including qualifications outside paragraphs.
        parts = re.split(r"</(?:h[1-6]|li|p|small|aside)>|<br\b[^>]*>", body, flags=re.I)
        lines = [text for part in parts if (text := clean(part))]
        content = " ".join(lines)
        wrapper = re.sub(r'data-cmp-data-layer="[^"]*"', "", match[0].split(">")[0])
        if topic == "registration" and not UNSAFE.search(wrapper + body) and "<table" not in body:
            # A soft line break can separate the two deadlines in the same paragraph.
            paragraphs = re.sub(r"<br\b[^>]*>", " ", body, flags=re.I)
            for part in re.split(r"</(?:h[1-6]|li|p|small|aside)>", paragraphs, flags=re.I):
                line = clean(part)
                normal = plain(line)
                for start, required in REGISTRATION_TERMS.items():
                    if normal.startswith(plain(start)) and all(term in normal for term in required):
                        notes.append(line)
        normal_content = plain(content)
        if UNSAFE.search(wrapper) and ("<table" in body or any(normal_content.startswith(plain(h)) for h in conditions)):
            raise ValueError("Hidden schedule component")
        for heading, phrases in conditions.items():
            if normal_content.startswith(plain(heading)):
                if UNSAFE.search(body) or not all(plain(p) in normal_content for p in phrases):
                    raise ValueError(f"Unverified conditions for {heading}")
                notes.extend(lines)
                seen.append(heading)
        if "<table" not in body or content.startswith("Date Opening hours (both centres)"):
            continue
        titles = re.findall(r"<h[34]\b.*?</h[34]>", body, re.S)
        title = matching_label(clean(titles[0]), tables) if len(titles) == 1 else None
        if title not in tables:
            raise ValueError("New or unrecognised table")
        seen.append(title)
        dates = re.findall(r'repo:modifyDate&quot;:&quot;([^&]+)', match[1] or "")
        if len(dates) != 1:
            raise ValueError("Missing table date")
        edited = datetime.strptime(dates[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if edited > now:
            raise ValueError("Future table date")
        if (now - edited).days > 366:
            notes.append(f"{title} table over 366 days old. Current fees unknown.")
        if topic == "impound":
            prefix = clean(body.partition(titles[0])[2].split("<table")[0])
            if ("pay a fee" if title == RELEASE else "microchipped") not in prefix:
                raise ValueError("Missing collection terms")
            notes.append(prefix)
        fees.extend(table_rows(body, title, tables[title], dates[0], skipped))
    if sorted(seen) != sorted([*tables, *conditions]) or not fees:
        raise ValueError("Missing or repeated schedule or conditions")
    if topic == "impound":
        notes.append("Council lists a release fee for seized or declared dangerous dogs but excludes "
                     "declared dangerous or menacing animals in the collection conditions. Eligibility unknown.")
    return fees, notes, skipped


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("schedule", choices=list(URL))
    parser.add_argument("--json", action="store_true")
    meta = provenance(URL["registration"], OWNER, licence=CREDIT)
    try:
        topic = parser.parse_args(argv).schedule
        meta = provenance(URL[topic], OWNER, licence=CREDIT)
        page = fetch_text(URL[topic])
        fees, notes, skipped = parse(page, topic, datetime.now(timezone.utc))
        meta = provenance(URL[topic], OWNER, licence=CREDIT, latest_data=max(f["modified_utc"] for f in fees))
        meta.update(conditions=notes, returned=len(fees), total=len(fees) + len(skipped), skipped=skipped,
                    partial=bool(skipped), skipped_count=len(skipped), paging_complete=True,
                    date_basis="Latest returned table edit (UTC). Fee effective dates unknown.")
        return result_envelope(fees, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, str(exc), meta, retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify fee schedule. {exc}", meta)


def main(argv):
    data = lookup(argv)
    m = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(CREDIT, m["source_url"], m["date_basis"], m["latest_data"], "retrieved", m["retrieved_at"])
        print(*m["conditions"], sep="\n")
        print(m["returned"], "of", m["total"], "fees")
        if m["partial"]:
            print("Partial results. Skipped", m["skipped_count"], *m["skipped"], sep="\n")
        for r in data["results"]:
            print(" | ".join(filter(None, [r["table"], r["group"], r["fee"], "AUD " + r["amount_aud"], r["note"]])))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
