#!/usr/bin/env python3
"""Read EECA Warmer Kiwi Homes grant amounts, criteria and restrictions."""
import argparse
import html
import json
import re
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Energy Efficiency and Conservation Authority"
URL = "https://www.eeca.govt.nz/co-funding-and-support/products/warmer-kiwi-homes-programme/information/"
NOTE = ("Published guidance only. Update date, local funding availability and personal eligibility unknown. "
        "Read grant amounts together with criteria and general considerations.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def topic_name(value):
    key = plain(value)
    return "heating" if key in ("heater", "heat pump", "heat pumps") else key


def one(pattern, page):
    values = re.findall(pattern, page, re.S)
    if len(values) != 1:
        raise ValueError("Missing or repeated guidance section.")
    return values[0]


def blocks(body, tag, count):
    # Keep visible link text, and reject extra elements rather than skipping conditions.
    body = re.sub(r'</?a(?: [^>]*)?>', '', body)
    pattern = rf"<{tag}>([^<]*)</{tag}>"
    items = [" ".join(html.unescape(s).split()) for s in re.findall(pattern, body)]
    if (re.sub(pattern, "", body).strip() or len(items) != count or not all(items)
            or len(set(items)) != count):
        raise ValueError("Changed or incomplete guidance list.")
    return items


PERCENT = re.compile(r"(?<![\w.+−-])(?:100(?:\.0+)?|[0-9]{1,2}(?:\.[0-9]+)?)%(?!\w)")
CAP = re.compile(r"\$(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{2})?(?!\w|[.,]\S)")


def grant(page, topic):
    insulation = topic == "insulation"
    heading = "Insulation" if insulation else "Heating"
    funding = one(rf'<h2>{heading}</h2>\s*<div class="typography block-content-inner">(.*?)</div>', page)
    if insulation:
        parts = re.fullmatch(r'\s*(.*?)<ul class="list-tick-compressed">(.*?)</ul>(.*)', funding, re.S)
        if not parts:
            raise ValueError("Missing insulation funding tiers.")
        intro = blocks(parts[1], "p", 2)
        rates = blocks(parts[2], "li", 3)
        estimates = blocks(parts[3], "p", 2)
        if (not all(PERCENT.search(item) for item in rates) or "average" not in estimates[0]
                or "save" not in estimates[1]):
            raise ValueError("Insulation funding or estimate format changed.")
        amounts = intro + rates
        title = "an insulation"
    else:
        amounts = blocks(funding, "p", 3)
        if not PERCENT.search(amounts[1]) or not CAP.search(amounts[1]):
            raise ValueError("Missing heating percentage or NZD cap.")
        title = "a heater"
    checklist = one(rf'<h3>To qualify for {title} grant:</h3>\s*'
                    r'<ul class="list-tick-compressed">(.*?)</ul>\s*</div>', page)
    criteria = blocks(checklist, "li", 3 if insulation else 4)
    if not any("built before" in line for line in criteria) or not any("Card" in line for line in criteria):
        raise ValueError("Unrecognised qualification criteria.")
    return [{"section": heading, "items": amounts}, {"section": "Qualification criteria", "items": criteria}]


def additional_support(page, heading):
    """Keep the assessment condition with each set of funded work."""
    body = one(rf'<h2\b[^>]*>{heading}</h2>\s*<div class="typography(?: block-content-inner)?">(.*?)</div>', page)
    if heading == "Community support":
        return blocks(body, "p", 2)
    if heading == "Funding for access work":
        intro, work, conditions = one(r"^(.*?)<ul>(.*?)</ul>(.*)$", body)
        items = blocks(intro, "p", 1) + blocks(work, "li", 3) + blocks(conditions, "p", 1)
    else:
        # Exclude only the trailing link to unrelated LED savings guidance.
        body = re.sub(r'<p><a href="[^"]+">Learn how LEDs[^<]*</a></p>\s*$', "", body)
        items = blocks(body, "p", 2)
    if not re.search(r"\bassessed\b", plain(items[-1])):
        raise ValueError("Missing assessment condition.")
    return items


class PageLinks(HTMLParser):
    has_next = False

    def handle_starttag(self, tag, attrs):
        if tag in {"a", "area", "link"}:
            for name, value in attrs:
                if name == "rel" and value and "next" in value.lower().split():
                    self.has_next = True


def has_next_page(page):
    links = PageLinks()
    try:
        links.feed(page)
        links.close()
    except AssertionError as exc:
        raise ValueError("Malformed HTML declaration") from exc
    return links.has_next


def sections(page, topic, issues):
    page = re.sub(r"<script\b.*?</script>|<!--.*?-->", "", page, flags=re.S | re.I)
    if (page.count("</html>") != 1 or "\ufffd" in page or '<h1 id="topContent"><span>Warmer Kiwi Homes</span>' not in page
            or page.count('class="list-tick-compressed"') != 3):
        raise ValueError("Incomplete or unexpected EECA information page.")
    if has_next_page(page):
        raise ValueError("Unexpected pagination. Source may be incomplete.")
    rows = grant(page, topic)
    general = one(r'<span>\s*General considerations\s*</span>\s*</button>\s*'
                  r'<div [^>]+>\s*<ul>(.*?)</ul>\s*</div>', page)
    items = blocks(general, "li", 10)
    for term in ("heat pumps", "funding", "wall insulation", "rentals"):
        if not any(term in plain(item) for item in items):
            raise ValueError("Missing general considerations.")
    rows.append({"section": "General considerations", "items": items})
    if topic == "heating":
        heading = "Change to Warmer Kiwi Homes wood and pellet burner grants"
        try:
            change = one(rf"<h4>{heading}</h4>(.*?)</div>", page)
            rows.append({"section": heading, "items": blocks(change, "p", 4)})
        except ValueError as exc:
            issues.append(f"{heading}: {exc}")
    headings = ["Community support", "Funding for access work"]
    if topic == "insulation":
        headings.append("LED downlights")
    for heading in headings:
        try:
            rows.append({"section": heading, "items": additional_support(page, heading)})
        except ValueError as exc:
            issues.append(f"{heading}: {exc}")
    return rows


def fetch_page(url):
    body, _, final = nzfetch.fetch_bytes(
        url, allowed_hosts={"www.eeca.govt.nz"}, timeout=12, max_bytes=1_000_000, expect_json=False)
    target, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != target.scheme or actual.hostname != target.hostname
            or actual.path.removesuffix("/") != target.path.removesuffix("/") or actual.query):
        raise ValueError("Redirect changed the requested source")
    return body.decode("utf-8")


def run(argv):
    meta = provenance(URL, OWNER, licence="EECA, all rights reserved")
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        parser.add_argument("topic", type=topic_name, choices=["insulation", "heating"])
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        page = fetch_page(URL)
        meta = provenance(URL, OWNER, licence="EECA, all rights reserved")
        issues = []
        rows = sections(page, args.topic, issues)
        meta.update(topic=args.topic, currency="NZD", page_updated=None, note=NOTE,
                    partial=bool(issues), skipped_count=len(issues), issues=issues,
                    total=len(rows), returned=len(rows), paging_complete=True)
        return result_envelope(rows, meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except ValueError as exc:
        return error_envelope(6, f"Could not verify grant guidance: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        meta = out["meta"]
        print(f"{OWNER} | {URL} | retrieved {meta['retrieved_at']} | {meta['total']} sections | NZD")
        print(NOTE)
        if meta["partial"]:
            print(f"Partial guidance. Skipped {meta['skipped_count']}", *meta["issues"], sep=" | ")
        for row in out["results"]:
            print(row["section"])
            for item in row["items"]:
                print("-", item)
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
