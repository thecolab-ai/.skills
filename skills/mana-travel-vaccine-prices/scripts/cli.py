#!/usr/bin/env python3
"""Read the published Mana Medical Centre travel vaccine price list."""
import unicodedata
import argparse
from collections import Counter
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from provenance import provenance, result_envelope, error_envelope

HOST = "www.manamedical.co.nz"
URL = f"https://{HOST}/travel-vaccine-pricing/"
API = f"https://{HOST}/wp-json/wp/v2/pages/2853?_fields=link,modified_gmt,title,content,status"
OWNER = "Mana Medical Centre Ltd"
TITLE = "Travel Vaccine Pricing"
NOTICE = ("Published prices only. Effective date, current charges and availability unknown. "
          "Confirm with the clinic. Appointment charges are separate. "
          "The clinic marks multiple doses with *. Labels as published, not medical guidance.")
INACTIVE = re.compile(r"""<(?:strike|s|del|template|script|style|noscript)\b|\shidden\b|line-through"""
                      r"""|aria-hidden\s*=\s*['"]?true|display\s*:\s*none|visibility\s*:\s*hidden""", re.I)


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def clean(text):
    return " ".join(html.unescape(text).split())


def matches(row, term):
    disease = plain(row["disease"])
    if term in disease or term in plain(row["vaccine_label"]):
        return True
    # Only expand variants on this list. Keep the original label in the result.
    term = re.sub(r"^hep\s+([ab])\b", r"hepatitis \1", term)
    term = re.sub(r"^hepatitis a\s*(?:and|[&+/])\s*b\b", "hepatitis a & b", term)
    if disease.startswith("hepatitis a & b") and term in disease.replace("a & b", "b"):
        return True
    if disease == "dip, tet, pertussis, and polio":
        disease = "diphtheria, tetanus, pertussis, and polio"
    return term.replace("enchepalitis", "encephalitis") in disease.replace("enchepalitis", "encephalitis")


def pricing_notes(rendered):
    intro = re.sub(r"<!--.*?-->", "", rendered, flags=re.S).split("<table>")[0]
    paragraphs = [clean(re.sub(r"<[^>]*>", " ", p)) for p in re.findall(r"<p\b[^>]*>(.*?)</p>", intro, re.S)]
    notes = []
    equal = "all travelers are charged equally whether registered patients of MMC or not."
    prefix = "The Travel Clinic at Mana Medical Centre (MMC) is run as a separate entity and "
    if any(p in (equal, prefix + equal) for p in paragraphs):
        notes.append("The clinic lists equal charges for registered and unregistered travellers.")
    if any("change your mind, change your itinerary, or receive your travel advice and vaccinations elsewhere" in p
           and p.endswith("Please be aware that you may incur a small admin fee at this time.") for p in paragraphs):
        notes.append("Changing plans or using another provider may incur a small administration fee.")
    return notes


def appointment(intro, label, pattern):
    paragraph, = [clean(p) for p in re.findall(r"<p>([^<>]*)</p>", intro) if label in p]
    match = re.fullmatch(pattern, paragraph)
    if not match:
        raise ValueError("Changed consultation charges")
    low, high = match.groups()
    if int(low) > int(high):
        raise ValueError("Invalid appointment range")
    return paragraph


def parse(doc, now):
    if (doc["status"] != "publish" or doc["link"] != URL or doc["content"]["protected"] is not False
            or doc["title"]["rendered"] != TITLE):
        raise ValueError("Unexpected clinic page")
    modified = datetime.strptime(doc["modified_gmt"], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    if modified > now:
        raise ValueError("Future page update")
    page = re.sub(r"<!--.*?-->", "", doc["content"]["rendered"], flags=re.S)
    intro, table = page.split("<table>")
    if (page.count("<table") != 1 or INACTIVE.search(intro) or "�" in clean(intro)
            or not re.search(r"<h2\b[^>]*>Travel Vaccine Pricing</h2>", intro)
            or re.search(r"""rel=['"]next|<!--""", page)
            or "all prices are for a single dose of the vaccine * indicates more than one dose required" not in intro):
        raise ValueError("Unverified price basis or page layout")
    nurse = appointment(intro, "administration/travel nurse appointment",
                        r"The cost of your appointment will be dependent on [^$]+\. "
                        r"The administration/travel nurse appointment will cost between \$([1-9]\d*) [–-] \$([1-9]\d*)\.")
    fever = appointment(intro, "Yellow Fever consultation",
                        r"If you require a Yellow Fever consultation [^$]+ this will cost from "
                        r"\$([1-9]\d*) to \$([1-9]\d*) depending on the number of people requiring vaccination / certification\.")
    if intro.count("$") != 4:
        raise ValueError("Changed consultation charges")
    body, = re.findall(r"^\s*<tbody>(.*?)</tbody>\s*</table>", table, re.S)
    header, *records = re.findall(r"<tr\b[^>]*>.*?</tr>", body, re.S)
    if (len(records)+1 != body.count("<tr") or len(records)+1 != body.count("</tr>")
            or INACTIVE.search(header) or header.count("<td") != 3
            or [clean(c) for c in re.findall(r'<td(?: width="\d+")?>([^<>]*)</td>', header)]
            != ["Disease", "Vaccine / Doses required", "Price per dose"]):
        raise ValueError("Changed price columns or incomplete table")
    if not records:
        raise ValueError("No vaccine rows to verify under the price headings")
    candidates, skipped = [], []
    counts = Counter()
    for pos, raw in enumerate(records, 1):
        cells = [clean(s) for s in re.findall(r'<td(?: width="\d+")?>([^<>]*)</td>', raw)]
        name = clean(re.sub("<[^>]+>", " ", raw)) or "unknown"
        ref = f"row {pos}: {name.split('$')[0].strip() or 'unknown'}"
        # A damaged price can still conflict with another row for this product.
        if len(cells) >= 2:
            key = (cells[0].rstrip(" *").casefold(), cells[1].casefold())
            counts[key] += 1
        if (len(cells) != 3 or raw.count("<td") != 3 or INACTIVE.search(raw) or "�" in name
                or not all(cells) or raw.count("$") != 1 or not re.fullmatch(r"\$[1-9]\d*\.\d\d", cells[-1])):
            skipped.append(ref)
            continue
        disease, vaccine, price = cells
        candidates.append((key, ref, dict(disease=disease, vaccine_label=vaccine, price_per_dose=price)))
    rows = []
    for key, ref, row in candidates:
        if counts[key] != 1:
            skipped.append(ref)
        else:
            rows.append(row)
    if skipped and not rows:
        raise ValueError("No verifiable prices")
    return rows, skipped, [nurse, fever], modified


def read_json(url):
    def identity(value):
        parts = urlsplit(value)
        return (parts.scheme, parts.netloc.lower().removesuffix(":443"), parts.path.removesuffix("/"),
                sorted(parse_qsl(parts.query, keep_blank_values=True)))

    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts=[HOST], timeout=15, max_bytes=200000,
        accept="application/json,*/*", expect_json=True)
    if identity(final) != identity(url):
        raise ValueError("Redirect changed the requested page or query")

    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate JSON field")
        return fields

    return json.loads(body.decode("utf-8", errors="replace"), object_pairs_hook=unique_fields)


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--search", help="Part of the published disease or vaccine label")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args(argv)
        term = plain(clean(args.search or ""))
        if args.search is not None and not term:
            raise ValueError("Supply a nonblank search")
    except ValueError as exc:
        return error_envelope(2, str(exc), provenance(URL, OWNER))
    try:
        doc = read_json(API)
        now = datetime.now(timezone.utc)
        rows, skipped, appointments, modified = parse(doc, now)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 6 if isinstance(exc, nzfetch.UnexpectedReply) else 5
        return error_envelope(code, str(exc), provenance(URL, OWNER), retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify clinic price list ({exc})", provenance(URL, OWNER))
    results = [r for r in rows if matches(r, term)]
    meta = provenance(URL, OWNER, licence="Copyright " + OWNER, latest_data=modified.strftime("%Y-%m-%dT%H:%M:%SZ"))
    meta.update(api_url=API, effective_date=None, currency="NZD", appointments=appointments,
                pricing_notes=pricing_notes(doc["content"]["rendered"]),
                total=len(rows)+len(skipped), returned=len(results), skipped_count=len(skipped), skipped=skipped,
                partial=bool(skipped), paging_complete=True, notice=NOTICE, page_over_year_old=(now-modified).days > 365)
    if not results:
        return error_envelope(6 if skipped else 2, "No verified match in published rows", meta)
    return result_envelope(results, meta)


def main(argv):
    d = lookup(argv)
    m = d["meta"]
    if "--json" in argv:
        print(json.dumps(d, ensure_ascii=False))
    elif "error" in d:
        print(d["error"]["message"], *m.get("skipped", []), m["source_url"], m["retrieved_at"], file=sys.stderr)
    else:
        print(OWNER, "page modified", m["latest_data"], "over a year ago" if m["page_over_year_old"] else "")
        print(m["notice"])
        print(m["returned"], "of", m["total"], "rows. NZD per dose.")
        if m["partial"]:
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in d["results"]:
            print(*r.values(), sep=" | ")
        print("Separate appointments (NZD)", *m["appointments"], sep="\n")
        for note in m["pricing_notes"]:
            print(note)
        print(URL, "retrieved", m["retrieved_at"])
    return d.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
