#!/usr/bin/env python3
"""Read the NT Government's published bus fare change and passenger groups."""
import argparse
from collections import Counter
from datetime import datetime, timedelta
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from zoneinfo import ZoneInfo

from provenance import provenance, result_envelope, error_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

URL = "https://nt.gov.au/driving/public-transport-cycling/public-buses/fares"
OWNER = "Northern Territory Government"
NOTE = ("Published change, implementation unconfirmed. AUD. NT dates use ACST (UTC+09:30). "
        "Passenger categories are source wording. Individual eligibility unknown.")


# HTML rel is a space-separated list of link types.
NEXT_LINK = re.compile(r"""\srel\s*=\s*(?:"(?:[^"]*\s)?next(?=\s|")|'(?:[^']*\s)?next(?=\s|')|next(?=[\s>]))""", re.I)


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def clean(fragment):
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", fragment)).split())
    return re.sub(r" +([.,])", r"\1", text)


def plain(text):
    """Compare passenger labels without changing their published spelling."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split()).rstrip(".")


def damaged(fragment):
    return ("\ufffd" in clean(fragment) or re.search(
        r'<(?:s|strike|del|script|table)\b|line-through|display\s*:\s*none|visibility\s*:\s*(hidden|collapse)'
        r'|\shidden\b|\saria-hidden\s*=\s*["\']?true', fragment, re.I))


def categories(body, label, rows, skipped):
    """Read each individual list entry without borrowing a nearby label."""
    groups = re.findall(r"<ul\b[^>]*>.*?</ul>", body, re.S)
    anchor = {"free": "free for", "paying": "passengers pay", "payment": "Accepted payment methods"}
    prefix = body.split("<ul", 1)[0]
    if (len(groups) != 1 or damaged(prefix + groups[0].split(">", 1)[0])
            or anchor[label] not in clean(prefix)):
        skipped.append(label + " list")
        return None
    group = groups[0]
    # Bound entries at the next opening tag so an unclosed item cannot
    # swallow a subsequent passenger group.
    prefix, *items = re.split(r"(?=<li\b)", group.removesuffix("</ul>"))
    if not items or clean(prefix) or group.count("<ul") != 1:
        skipped.append(label + " list layout")
        return None
    for pos, item in enumerate(items, 1):
        if (item.count("</li>") != 1 or not item.rstrip().endswith("</li>")
                or not clean(item) or damaged(item)):
            skipped.append(f"{label} entry {pos}")
        else:
            rows.append(dict(category=label, description=clean(item)))
    remainder = body.replace(group, "")
    if damaged(remainder):
        skipped.append(label + " conditions")
        return None
    return clean(remainder)


def durations(fragment):
    # Keep the whole number so "1.3 hours" cannot pass as "3 hours".
    return set(re.findall(r"\b(\d+(?:[.,]\d+)?)[\s–‑-]+hours?\b", clean(fragment), re.I))


def parse(page, today):
    if ("<h1>Bus tickets and fares</h1>" not in page or "</html>" not in page
            or NEXT_LINK.search(page) or re.search(r"pagination|load more", page, re.I)):
        raise ValueError("Incomplete or unexpected fares page")
    stamp, = re.findall(r'<meta name="dcterms.modified" content="([^"]+)"', page)
    modified = datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S").date()
    if modified > today:
        raise ValueError("Unexpected modification date")
    text, = re.findall(r"<h1>Bus tickets and fares</h1>(.*?)<!-- coveooff: index -->", page, re.S)
    text = re.sub(r"<!--.*?-->|<style\b.*?</style>", "", text, flags=re.S | re.I)
    sections = re.findall(r"(<h2\b[^>]*>.*?</h2>)(.*?)(?=<h2\b|$)", text, re.S)
    if not sections or len(sections) != text.count("<h2") or len(sections) != text.count("</h2>"):
        raise ValueError("Cannot delimit fare sections")

    def get(label):
        matches = [(h, b) for h, b in sections if re.fullmatch(label, clean(h))]
        if len(matches) != 1 or damaged(matches[0][0]):
            raise ValueError("Missing or repeated fare heading")
        return clean(matches[0][0]), matches[0][1]

    heading, notice = get(r"Bus fares return \d+ [A-Za-z]+ \d{4}")
    _, fare = get("New fare")
    if damaged(notice + fare):
        raise ValueError("Unreadable fare period or rate")
    effective = datetime.strptime(heading, "Bus fares return %d %B %Y").date()
    last, = re.findall(r"free up until last services on (\d+ [A-Za-z]+ \d{4})", clean(notice))
    last_free = datetime.strptime(last, "%d %B %Y").date()
    if (last_free + timedelta(days=1) != effective
            or effective.strftime("%A %d %B %Y").replace(" 0", " ") not in clean(notice)):
        raise ValueError("Conflicting fare start dates")
    (amount, hours), = re.findall(r"\$(\d+(?:\.\d{2})?) for ([1-9]\d*) hours of travel", clean(fare))
    if (set(re.findall(r"\$([\d.]*\d)", clean(fare))) != {amount}
            or durations(fare) != {hours}
            or "transfer between buses" not in clean(fare)):
        raise ValueError("Conflicting fare or missing transfer conditions")
    rows, skipped = [], []
    notes = {}
    for label, pattern in (("free", "Who is still eligible for free travel"), ("paying", r"Who pays \$[\d.]+"),
                           ("payment", "Paying your fare"), ("tap", "How to tap on and off"),
                           ("group", "Group travel"), ("compliance", "Compliance")):
        try:
            title, body = get(pattern)
        except ValueError:
            skipped.append(label + " heading")
            continue
        if label == "paying" and (title != "Who pays $" + amount or
                                  set(re.findall(r"\$([\d.]*\d)", clean(body))) != {amount}
                                  or durations(body) != {hours}):
            skipped.append("paying rate or duration conflict")
            continue
        if label == "tap":
            # Keep missed taps separate from the conditions for switching devices.
            parts = re.split(r"(<h3\b[^>]*>.*?</h3>)", body, flags=re.S)
            if len(parts) != 3 or clean(parts[1]) != "If you forget to tap off" or damaged(parts[1]):
                skipped.append("tap conditions and missed tap heading")
                continue
            body, _, missed = parts
            if not clean(missed) or damaged(missed) or durations(missed) != {hours}:
                skipped.append("missed tap conditions or duration")
            else:
                notes["missed_tap"] = clean(missed)
        if label in ("group", "tap", "compliance"):
            if clean(body) and not damaged(body):
                notes[label] = clean(body)
            else:
                skipped.append(label + " conditions")
            continue
        conditions = categories(body, label, rows, skipped)
        if conditions:
            notes[label] = conditions
    counts = Counter(plain(r["description"]) for r in rows)
    verified = []
    for row in rows:
        if counts[plain(row["description"])] > 1:
            skipped.append("Repeated " + row["category"] + " entry " + row["description"])
        else:
            verified.append(row)
    rows = verified
    if not rows:
        raise ValueError("No verifiable fare categories")
    meta = provenance(URL, OWNER, latest_data=modified.isoformat())
    meta.update(announced_start=effective.isoformat(), free_through_last_service=last_free.isoformat(),
                local_date=today.isoformat(), page_age_days=(today - modified).days, timezone="Australia/Darwin",
                fare_aud=amount, period_hours=int(hours), announcement=clean(notice), fare_terms=clean(fare),
                conditions=notes, returned=len(rows), skipped_count=len(skipped), skipped=skipped, partial=bool(skipped),
                paging_complete=True, total=len(rows) if not skipped else None, note=NOTE)
    return result_envelope(rows, meta)


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts=["nt.gov.au"], timeout=15, max_bytes=1_000_000)
    if final.split("#", 1)[0].rstrip("/") != url:
        raise ValueError("Redirected to a different source page")
    return body.decode("utf-8")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    try:
        parser.parse_args(argv)
        page = fetch_page(URL)
        return parse(page, datetime.now(ZoneInfo("Australia/Darwin")).date())
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        if isinstance(exc, nzfetch.UnexpectedReply):
            code = 6
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except ValueError as exc:
        return error_envelope(6, f"Cannot verify fare announcement ({exc})", provenance(URL, OWNER))


def main(argv):
    doc = lookup(argv)
    m = doc["meta"]
    if "--json" in argv:
        print(json.dumps(doc, ensure_ascii=False))
    elif "error" in doc:
        print(doc["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, URL, "retrieved", m["retrieved_at"], "page modified", m["latest_data"],
              f"({m['page_age_days']} days old)")
        print(NOTE, m["announcement"], m["fare_terms"], sep="\n")
        print(m["returned"], "of", m["total"] or "unknown", "entries")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"], sep=" | ")
        for label in ("free", "paying", "payment", "tap", "missed_tap", "group", "compliance"):
            print(label.replace("_", " ").title())
            for row in doc["results"]:
                if row["category"] == label:
                    print(" -", row["description"])
            print(m["conditions"].get(label, "Conditions unknown"))
    return doc.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
