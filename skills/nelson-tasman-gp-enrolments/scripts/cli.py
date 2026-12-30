#!/usr/bin/env python3
"""Read GP enrolment labels and fee bands from Nelson Bays Primary Health."""
import argparse
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import error_envelope, provenance, result_envelope

HOST = "www.nbph.org.nz"
URL = f"https://{HOST}/services/find-a-gp"
FEES = f"https://{HOST}/services/gp-fees-table"
OWNER = "Nelson Bays Primary Health"
AGES = ["<14", "14-17", "18-24", "25-44", "45-64", "65+"]
LABELS = {"welcome": "New Patients Welcome", "limited": "Limited Enrolments", "closed": "Not Currently Enrolling"}
NOTICE = ("Undated listings may be outdated. Actual enrolment, visit cost and appointment availability unknown. "
          "Fees in NZD by age in years. CSC means Community Services Card.")


class Invalid(Exception):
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
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", text)).split())


def practice(card):
    (path, title), = re.findall(r'<a href="(/services/find-a-gp/[a-z0-9-]+)"><h3>(.*?)</h3>', card, re.S)
    detail, = re.findall(r'<a [^>]*class="learn-more"[^>]*>', card)
    if re.findall(r'\bhref="([^"]+)"', detail) != [path]:
        raise ValueError("Conflicting practice links")
    name = clean(title)
    location, = re.findall(r'class="info--location info-wrapper">(.*?)</div>', card, re.S)
    address, = re.findall(r'<p>(.*?)</p>', location, re.S)
    if clean(location) != clean(address):
        raise ValueError("Unexpected address text")
    (flags, display), = re.findall(r'class="info--patients info-wrapper patients([^"]*)">(.*?)'
                                   r'<div class="info--limited-patients info-wrapper">', card, re.S)
    primary, = re.findall(r'<p class="(?:new|no)-patients">([^<]+)</p>', display)
    if clean(display) != primary:
        raise ValueError("Unrecognised enrolment condition")
    # One visible condition can follow the label. Refuse any additional text
    # through the end of the card, including a changed wrapper or nested block.
    block, = re.findall(r'<div class="info--limited-patients info-wrapper">(.*?)'
                        r'<a [^>]*class="learn-more"', card, re.S)
    limited, = re.findall(r'<p class="limited-patients">([^<]+)</p>', block)
    notes = [clean(body) for classes, body in re.findall(r'<p class="([^"]+)">(.*?)</p>', block, re.S)
             if "limited-patients--text" in classes.split()]
    if clean(block) != " ".join([limited, *notes]) or not all(notes):
        raise ValueError("Unrecognised enrolment restriction")
    if (not name or not clean(address) or flags not in ("", " limited")
            or primary not in (LABELS["welcome"], LABELS["closed"]) or limited != LABELS["limited"]
            or (flags and primary == LABELS["closed"]) or len(notes) > 1):
        raise ValueError("Changed enrolment display")
    state = "limited" if flags else "welcome" if primary == LABELS["welcome"] else "closed"
    phones = re.findall(r'class="info--contact info-wrapper">(?:<i [^>]+></i>)?\s*<p>([0-9 ]+)</p>', card)
    # The limited block, including its note, is hidden unless the wrapper selects it.
    return dict(practice=name, address=clean(address), url=f"https://{HOST}{path}", enrolment=state,
                phone=clean(phones[0]) if len(phones) == 1 else None,
                restriction=notes[0] if flags and notes else None, fees={})


def practices(page, skipped):
    cards = page.split('<div class="gp" data-item-id=')[1:]
    if not cards or page.count('class="gp-directory-wrapper"') != 1 or len(cards) < page.count('class="learn-more"'):
        raise ValueError("Incomplete practice directory")
    rows = {}
    for number, card in enumerate(cards, 1):
        title = re.search(r"<h3>(.*?)</h3>", card, re.S)
        name = (clean(title[1]) if title else "") or f"Practice #{number}"
        try:
            if name in rows:
                raise ValueError("Duplicate practice")
            rows[name] = practice(card)
        except ValueError as exc:
            skipped[name] = f"directory entry {number} ({exc})"
    return rows


def add_prices(row, fields, group):
    attrs, marker = fields[1]
    if attrs == ' class="patients limited"' and "Limited" in marker:
        state = "limited"
    elif attrs == ' class="patients"' and "No New" in marker:
        state = "closed"
    elif (attrs == ' class="patients"' and 'class="patients-welcome"' in marker
          and "fa-user-check" in marker and "fa-users-slash" not in marker):
        state = "welcome"
    else:
        raise ValueError("Unknown table enrolment marker")
    if row["enrolment"] != state:
        row["enrolment"] = "unknown"
    if any(attrs or "<" in value for attrs, value in fields[2:]):
        raise ValueError("Unexpected fee formatting")
    amounts = [clean(v) for _, v in fields[2:]]
    if group in row["fees"] or any(not re.fullmatch(r"FREE|\$?\d+\.\d{2}", v) for v in amounts):
        raise ValueError("Missing price or duplicate practice")
    row["fees"][group] = dict(zip(AGES, amounts))


def add_fees(page, rows, skipped):
    blocks = re.findall(r"<h3[^>]*>(Fees for [^<]+)</h3>.*?<table class=\"fees-comparison-table\">(.*?)</table>", page, re.S)
    groups = {"Fees for Non-Community Service Card Holders": "without_csc",
              "Fees for Community Service Card Holders": "with_csc"}
    if [heading for heading, _ in blocks] != list(groups) or page.count("<table") != 2:
        raise ValueError("Missing cardholder table")
    for title, table in blocks:
        header, body = table.split("<tbody>")
        headings = [clean(x) for x in re.findall(r"<th\b[^>]*>(.*?)</th>", header, re.S)]
        records = re.findall(r"<tr>(.*?)</tr>", body, re.S)
        if (headings != ["Practice", "New Patients", *AGES] or not records
                or body.count("<tr") != len(records) or "</tbody>" not in body):
            raise ValueError("Changed age bands or incomplete fee table")
        for number, record in enumerate(records, 1):
            fields = re.findall(r"<td([^>]*)>(.*?)</td>", record, re.S)
            name = (clean(fields[0][1]) if fields else "") or f"{title} row {number}"
            if name in skipped:
                continue
            try:
                if len(fields) != len(headings) or record.count("<td") != len(fields):
                    raise ValueError("Incomplete fee row")
                if name not in rows:
                    raise ValueError("No matching directory entry")
                row = rows[name]
                add_prices(row, fields, groups[title])
            except ValueError as exc:
                skipped[name] = f"{title} ({exc})"


def parse(directory, fees, skipped=None):
    paging = r"""\brel\s*=\s*(?:['"][^'"<>]*\bnext\b|next\b)|>Load more<"""
    if any("</html>" not in s or re.search(paging, s, re.I) for s in (directory, fees)):
        raise ValueError("Incomplete or paginated source")
    if skipped is None:
        skipped = {}
    rows = practices(directory, skipped)
    add_fees(fees, rows, skipped)
    for name, row in list(rows.items()):
        if name in skipped or len(row["fees"]) != 2:
            skipped.setdefault(name, "Missing fee table entry")
            del rows[name]
            continue
        row["label"] = LABELS.get(row["enrolment"])
        if not row["label"]:
            row["warning"] = "Directory indicators conflict. Enrolment unknown."
    if not rows:
        raise ValueError("No verifiable practices: " + ", ".join(skipped))
    return list(rows.values())


def fetch_page(url):
    raw, _, final = nzfetch.fetch_bytes(url, allowed_hosts=[HOST], timeout=15, max_bytes=2000000)
    if final.partition("#")[0].removesuffix("/") != url.removesuffix("/"):
        raise ValueError("Redirected away from the requested page")
    return raw.decode("utf-8", "replace")


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="part of name or address")
    parser.add_argument("--enrolment", type=plain, choices=[*LABELS, "unknown"])
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain((args.search or "").strip())
        if args.search is not None and not term:
            raise Invalid("Supply search text")
        skipped = {}
        rows = parse(fetch_page(URL), fetch_page(FEES), skipped)
        selected = [r for r in rows if (not args.enrolment or args.enrolment == r["enrolment"])
                    and (term in plain(r["practice"]) or term in plain(r["address"]))]
        meta = provenance(URL, OWNER, licence="© Nelson Bays Primary Health. No open licence identified.")
        meta.update(fee_source_url=FEES, listed=len(rows) + len(skipped), returned=len(selected), total=len(selected),
                    partial=bool(skipped), skipped_count=len(skipped),
                    skipped=[f"{name}: {why}" for name, why in skipped.items()],
                    paging_complete=True, data_date=None, currency="NZD", notice=NOTICE)
        if not selected:
            if skipped:
                return error_envelope(6, "Cannot verify a match in the incomplete GP directory.", meta)
            return error_envelope(2, "No matching GP listings. Check the name or enrolment filter.", meta)
        return result_envelope(selected, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, IndexError) as exc:
        return error_envelope(6, f"Could not verify GP listings ({exc}). Check the directory.", provenance(URL, OWNER))


def main(argv):
    data = run(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], URL, FEES, meta["retrieved_at"], *meta.get("skipped", []), file=sys.stderr)
    else:
        print(OWNER, "|", meta["total"], "of", meta["listed"], "practices")
        print(meta["notice"])
        if meta["partial"]:
            print(f"Skipped {meta['skipped_count']} practices", *meta["skipped"], sep="\n")
        for row in data["results"]:
            print(row["practice"], "|", row["address"], "|", row["label"] or row["warning"])
            if row["phone"]:
                print("Phone", row["phone"])
            if row["restriction"]:
                print(row["restriction"])
            for key, fees in row["fees"].items():
                print(key, " | ".join(f"{age}: {fee}" for age, fee in fees.items()))
            print(row["url"])
        print(URL, FEES, "retrieved", meta["retrieved_at"])
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
