#!/usr/bin/env python3
"""Read Education Gazette vacancy listings or one reference's closing timestamp."""
import argparse
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import unicodedata
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "gazette.education.govt.nz"
URL = f"https://{HOST}/vacancies"
OWNER = "Ministry of Education – Education Gazette"
REFERENCE = r"[A-Za-z0-9_-]{6}"
REGIONS = ("northland", "auckland", "waikato", "bay-of-plenty", "gisborne", "hawkes-bay", "taranaki",
           "manawatu-whanganui", "wellington", "tasman-nelson", "marlborough", "west-coast", "canterbury",
           "otago", "southland", "north-island", "south-island")
NOTE = ("Search dates omit the year. Use --reference for the full deadline. "
        "Remote listings can show other regions. Current availability unknown.")
BEGINNER = "Suitable for beginning teachers"


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class InvalidInput(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InvalidInput(message)


def clean(s):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", s)).split())


def key(s):
    return "".join(c for c in plain(s) if c.isalnum())


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--keywords", help="role, subject or school")
    parser.add_argument("--region", help=", ".join(REGIONS))
    parser.add_argument("--beginning", action="store_true", help=BEGINNER)
    parser.add_argument("--page", type=int)
    parser.add_argument("--reference", help="case-sensitive vacancy reference, used alone")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    params = {}
    if args.keywords is not None:
        q = args.keywords.strip()
        if not key(q) or not q.isprintable() or len(q) > 200:
            parser.error("Use a keyword up to 200 characters")
        if q.startswith("1") and re.fullmatch(REFERENCE, q):
            parser.error("Use --reference for vacancy references")
        params["q"] = q
    if args.region is not None:
        region = next((r for r in REGIONS if key(r) == key(args.region)), None)
        if not region:
            parser.error("Unknown region. Choose from " + ", ".join(REGIONS))
        params["region"] = region
    if args.beginning:
        params["beginning"] = "1"
    if args.page is not None and not 1 <= args.page <= 999:
        parser.error("Use page 1 to 999")
    if args.reference is not None and (params or args.page or not re.fullmatch(REFERENCE, args.reference)):
        parser.error("Use a six-character reference without search options")
    return args.reference, params, args.page or 1


def one(pattern, body, field):
    values = re.findall(pattern, body, re.S)
    if len(values) != 1:
        raise ValueError(f"Missing or changed {field}")
    return values[0]


def paragraph(body, field):
    value = one(r'<p class="[^"]*_' + field + r'">(.*?)</p>', body, field)
    if not clean(value):
        raise ValueError(f"Missing {field}")
    return value


def facts(body):
    org = paragraph(body, "org")
    name = clean(one(r"<strong>(.*?)</strong>", org, "organisation"))
    regions = clean(one(r'<span class="[^"]*_region">(.*?)</span>', org, "region")).lstrip("· ")
    tags = paragraph(body, "tags")
    labels = [clean(s) for s in re.findall(r"<span [^>]+>(.*?)</span>", tags)]
    if not name or not regions or not labels or not all(labels) or " ".join(labels) != clean(tags):
        raise ValueError("Incomplete organisation, region or employment tags")
    return dict(organisation=name, regions=regions, labels=labels)


def card(article):
    if "\ufffd" in html.unescape(article):
        raise ValueError("Unreadable vacancy text")
    ref, title = one(r'<a [^>]*data-reference="(' + REFERENCE + r')" href="/vacancies/\1">(.+?)</a>',
                     article, "vacancy link")
    if not clean(title) or clean(paragraph(article, "ref")) != "Reference: " + ref:
        raise ValueError("Mismatched vacancy reference or missing title")
    listed = clean(paragraph(article, "listed"))
    closing = clean(paragraph(article, "closeDate"))
    if not listed.startswith("Listed ") or not closing.startswith("Closes "):
        raise ValueError("Changed listing or closing label")
    return dict(reference=ref, title=clean(title), url=URL + "/" + ref, **facts(article),
                role_details=clean(paragraph(article, "details")),
                listed_label=listed, closing_label=closing)


def search(body, params, page, meta):
    echoes = re.findall(r'<button [^>]*value="([^"]*)" [^>]*name="search"', body)
    if not echoes or any(sorted(parse_qsl(html.unescape(s))) != sorted(params.items()) for s in echoes):
        raise ValueError("Gazette did not confirm the requested filters")
    total = int(one(r'<p role="status" [^>]+>(\d+) vacanc(?:y|ies)<span', body, "match count"))
    cards = re.findall(r"<article\b[^>]*>(.*?)</article>", body, re.S)
    if not total and not cards and "No open vacancies match" in body:
        raise InvalidInput("No matching Gazette vacancies. Availability unknown.")
    pages = (total + 19) // 20
    current = re.findall(r'aria-current="page" aria-label="Page (\d+)"', body)
    if current != ([str(page)] if pages > 1 else []) or page > pages:
        raise ValueError("Invalid or unconfirmed page. Check the page number.")
    offset = (page - 1) * 20
    if len(cards) != min(20, total - offset) or len(cards) != body.count("<article"):
        raise ValueError("Partial vacancy list")
    refs = [re.findall(r'data-reference="(' + REFERENCE + r')"', a) for a in cards]
    rows, skipped = [], []
    for i, (article, ids) in enumerate(zip(cards, refs), 1):
        try:
            if len(ids) != 1 or refs.count(ids) != 1:
                raise ValueError("Missing or repeated reference")
            row = card(article)
            if "beginning" in params and BEGINNER not in row["labels"]:
                raise ValueError("Beginning teacher label not confirmed")
            rows.append(row)
        except ValueError as exc:
            ref = ids[0] if len(ids) == 1 else "unknown reference"
            skipped.append(f"Listing {offset+i} ({ref}) {exc}")
    if not rows:
        raise ValueError("No verifiable listings. " + skipped[0])
    meta.update(partial=bool(skipped), skipped=skipped, skipped_count=len(skipped))
    meta.update(page=page, total=total, returned=len(rows), pages=pages, paging_complete=page == pages,
                next_page=page + 1 if page < pages else None, note=NOTE)
    return result_envelope(rows, meta)


def local(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return stamp.astimezone(NZ)


def detail(body, ref, meta):
    item = json.loads(one(r'<script [^>]*type="application/ld\+json"[^>]*>(.*?)</script>', body, "job posting"))
    title = clean(one(r"<h1[^>]*>(.*?)</h1>", body, "title")).removeprefix("Vacancy: ")
    fields = facts(body)
    if (item["@type"] != "JobPosting" or item["identifier"]["value"] != ref or item["url"] != URL + "/" + ref
            or not title or " ".join(item["title"].split()) != title
            or " ".join(item["hiringOrganization"]["name"].split()) != fields["organisation"]):
        raise ValueError("Unconfirmed vacancy identity")
    posted, closing = local(item["datePosted"]), local(item["validThrough"])
    now = datetime.now(NZ)
    date_label = clean(paragraph(body, "listed"))
    close_label = clean(paragraph(body, "closeDate"))
    clock = closing.strftime("%I:%M%p").lower().lstrip("0").replace(":00", "")
    if (posted > now or closing <= posted or date_label != f"Listed {posted.day} {posted:%B %Y}"
            or close_label != f"{closing:%A} {closing.day} {closing:%B %Y}, {clock}"):
        raise ValueError("Unconfirmed listing or closing dates")
    row = dict(reference=ref, title=title, url=item["url"], **fields, listed_label=date_label,
               closing_label=close_label, posted=posted.isoformat(), closes=closing.isoformat(),
               deadline_passed=closing <= now)
    meta.update(latest_data=posted.isoformat(), total=1, returned=1, paging_complete=True,
                note="Published deadline in Pacific/Auckland. Current availability unknown.")
    return result_envelope([row], meta)


def run(argv):
    meta = provenance(URL, OWNER, licence="Third-party vacancies. Permission required to reproduce.")
    try:
        ref, params, page = arguments(argv)
        if ref:
            meta["source_url"] += "/" + ref
        elif params or page > 1:
            meta["source_url"] += "?" + urlencode({**params, **({"page": page} if page > 1 else {})})
        body = nzfetch.fetch_text(meta["source_url"], timeout=14, allowed_hosts={HOST}, max_bytes=700_000)
        if "</html>" not in body or (ref and "\ufffd" in html.unescape(body)):
            raise ValueError("Incomplete Gazette page")
        return detail(body, ref, meta) if ref else search(body, params, page, meta)
    except InvalidInput as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.FetchError as exc:
        if exc.status == 404:
            return error_envelope(2, "Gazette page not found. Availability unknown.", meta)
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, f"network error: {exc}",
                              meta, retry_after=exc.retry_after)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return error_envelope(6, f"Cannot verify vacancy data: {exc}", meta)


def main(argv):
    result = run(argv)
    if "--json" in argv:
        print(json.dumps(result, ensure_ascii=False))
    elif "error" in result:
        print(result["error"]["message"], file=sys.stderr)
    else:
        m = result["meta"]
        print(f"{m['publisher']} • {m['source_url']} • retrieved {m['retrieved_at']}")
        print(f"{m['returned']} of {m['total']} • {m['note']}")
        if m.get("partial"):
            print("Partial. Skipped", m["skipped_count"], *m["skipped"])
        for r in result["results"]:
            print(f"\n{r['reference']} • {r['title']} • {r['organisation']} • {r['regions']}")
            print(" • ".join(r["labels"]))
            if "role_details" in r:
                print(r["role_details"])
            print(r["listed_label"], "•", r["closing_label"])
            if r.get("deadline_passed"):
                print("Published deadline has passed")
            print(r["url"])
        if m.get("next_page"):
            print(f"Next page: --page {m['next_page']}")
    return result.get("error", {}).get("code", 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
