#!/usr/bin/env python3
"""Find Creative New Zealand funding round pages or read one round's published statistics."""
import argparse
from datetime import date, datetime
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch
from nztime import NZ
from provenance import error_envelope, provenance, result_envelope

HOST = "creativenz.govt.nz"
BASE = "https://" + HOST
MAP = BASE + "/sitemap.xml"
PREFIX = BASE + "/funding-and-support/results/funding-rounds/"
OWNER = "Creative New Zealand"
LICENCE = "© Creative NZ. No open licence found."
SLUG = r"[a-z0-9][a-z0-9-]{0,159}"
FIELDS = {"Grants awarded": "grants_awarded", "Total funding awarded": "funding_awarded",
          "Eligible applications received": "eligible_applications", "Total funding requested": "funding_requested"}
INDEX_NOTE = ("Only funding round URLs in the sitemap. Historical coverage unknown. "
              "Modification dates describe pages, not award or results dates.")
ROUND_NOTE = ("Published round statistics only. Missing figures are unknown. Dollar amounts as printed, "
              "currency code unstated. Offers can cover multiple years. Payments unknown.")


def plain(text):
    """Text for comparing only: case, accents, quotes, dashes and odd spaces no longer matter."""
    text = re.sub("[\"'`\u00b4\u02bb\u02bc\u2018-\u201f\u2032-\u2036\uff07]", "", html.unescape(str(text or "")))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return " ".join(re.sub("[-\u2010-\u2015\u2212]", " ", text).casefold().split())


def search_words(text):
    # The site uses both 2022-23 and 202223 in round identifiers.
    text = plain(text).replace("/", " ").replace("&", " and ")
    return re.sub(r"\b(20[0-9]{2})([0-9]{2})\b", r"\1 \2", text).split()


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def require(ok):
    if not ok:
        raise ValueError("Unexpected funding results layout")


def index(doc):
    require("<!DOCTYPE" not in doc)
    root = ET.fromstring(doc)
    namespace, _, element = root.tag.rpartition("}")
    require(element == "urlset" and namespace.endswith("/schemas/sitemap/0.9"))
    prefix = namespace + "}"
    rows, skipped = {}, []
    seen = set()
    today = datetime.now(NZ).date()
    for position, entry in enumerate(root, 1):
        require(entry.tag == prefix + "url")
        slug = None
        try:
            loc, = entry.findall(prefix + "loc")
            url = (loc.text or "").strip()
            require(url and "\ufffd" not in url)
            if not url.startswith(PREFIX):
                continue
            require(re.fullmatch(SLUG, url[len(PREFIX):]))
            slug = url[len(PREFIX):]
            # A damaged date still leaves a readable identifier. Exclude both
            # occurrences regardless of which one has a usable date.
            if slug in seen:
                if rows.pop(slug, None) is not None:
                    skipped.append(dict(round=slug, reason="Repeated round identifier"))
                raise ValueError("Repeated round identifier")
            seen.add(slug)
            modified, = entry.findall(prefix + "lastmod")
            day = date.fromisoformat(modified.text or "")
            require(day <= today)
            rows[slug] = dict(round=slug, page_modified=day.isoformat(), url=url)
        except ValueError:
            skipped.append(dict(position=position, round=slug, reason="Invalid or repeated sitemap entry"))
    require(rows or skipped)
    return list(rows.values()), skipped


def programme_results(doc, url, title):
    # New Leaders reports programme selections without grant statistics.
    require(re.fullmatch(re.escape(PREFIX) + r"new-leaders-programme-[0-9]{4}", url)
            and title == "New Leaders Programme " + url[-4:] and "funding-results-stats" not in doc)
    intro, = re.findall(r'<p class="m-content--p_intro">(.*?)</p>', doc, re.S)
    text = " ".join(html.unescape(re.sub(r"<br\s*/?>", " ", intro)).split())
    require("<" not in text)
    eligible, = re.findall(r"We received ([0-9]+) eligible applications for the New Leaders Programme\.", text)
    (selected, year), = re.findall(r"We have selected ([0-9]+) participants for the ([0-9]{4}) kāhui \(cohort\)\.", text)
    return dict(eligible_applications=int(eligible), participants_selected=int(selected), cohort_year=int(year))


class VisibilityCheck(HTMLParser):
    """Reject result fields inside explicitly hidden markup."""

    def __init__(self):
        super().__init__()
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        style = attrs.get("style") or ""
        if tag in {"input", "img", "br", "hr", "link", "meta", "source", "wbr", "area", "base",
                   "col", "embed", "param", "track"}:
            return
        if ((self.hidden and self.hidden[-1] == tag) or "hidden" in attrs
                or re.search(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", style, re.I)):
            self.hidden.append(tag)
        if self.hidden:
            classes = (attrs.get("class") or "").split()
            require(tag != "h1" and not any(c.startswith("funding-results-") or
                    c in {"m-content--p_intro", "field-notificationdate"} for c in classes))

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()


def statistics(doc, url):
    require(doc.rstrip().endswith("</html>") and "\ufffd" not in doc)
    doc = re.sub(r"<!--.*?-->|<(script|style|template)\b[^>]*>.*?</\1>", " ", doc, flags=re.I | re.S)
    canonical, = re.findall(r'<link rel="canonical" href="([^"]+)"', doc)
    if "404 - Page not found" in doc:
        raise Invalid("No such funding round. Choose an exact identifier from --find.")
    require(canonical == url)
    visibility = VisibilityCheck()
    visibility.feed(doc)
    visibility.close()
    title, = re.findall(r"<h1\b[^>]*>([^<]+)</h1>", doc)
    require(title.strip() and 'class="funding-results-date"' in doc)
    stamp, = re.findall(r'Results posted:\s*</strong><strong class="field-notificationdate">([^<]+)</strong>', doc)
    posted = datetime.strptime(stamp.strip(), "%d %B %Y").date()
    require(posted <= datetime.now(NZ).date())
    pairs = re.findall(r'<p class="funding-results-stats-value">([^<]+)</p>\s*'
                       r'<p class="funding-results-stats-title">([^<]+)</p>', doc)
    row = dict.fromkeys(FIELDS.values())
    row.update(title=html.unescape(title).strip(), results_posted=posted.isoformat(), url=url)
    if not pairs:
        row.update(programme_results(doc, url, row["title"]))
        return row
    require(len(pairs) == doc.count('class="funding-results-stats-value"')
            == doc.count('class="funding-results-stats-title"') == doc.count('class="funding-results-stats"'))
    values = {}
    for text, label in pairs:
        field = FIELDS.get(label.strip())
        require(field and field not in values)
        value = text.strip()
        if field.startswith("funding_"):
            require(re.fullmatch(r"\$(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{2})?", value))
            values[field] = value
        else:
            require(re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", value))
            values[field] = int(value.replace(",", ""))
    require("grants_awarded" in values and "funding_awarded" in values)
    row.update(values)
    return row


def fetch_reply(url):
    body, _, final = nzfetch.fetch_bytes(url, allowed_hosts={HOST}, timeout=15, max_bytes=2_500_000)
    requested, actual = urlsplit(url), urlsplit(final)
    require(actual.scheme == "https" and actual.hostname == HOST and actual.port in (None, 443))
    doc = body.decode("utf-8", "replace")
    # Unknown rounds redirect to a shared error page that identifies the requested path.
    if url.startswith(PREFIX) and actual.path == "/Page-not-found":
        require(parse_qs(actual.query, keep_blank_values=True).get("item") == [requested.path])
        require(re.findall(r'<link rel="canonical" href="([^"]+)"', doc) == [BASE + "/page-not-found"]
                and re.findall(r"<h1\b[^>]*>([^<]+)</h1>", doc) == ["404 - Page not found"]
                and doc.rstrip().endswith("</html>"))
        raise Invalid("No such funding round. Choose an exact identifier from --find.")
    require(actual.path.removesuffix("/") == requested.path.removesuffix("/") and not actual.query)
    return doc


def run(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--find", help="Match all words in sitemap round identifiers")
    mode.add_argument("--round", help="Exact identifier returned by --find")
    parser.add_argument("--json", action="store_true")
    url = MAP
    try:
        args = parser.parse_args(argv)
        if args.round is not None:
            if not re.fullmatch(SLUG, args.round):
                raise Invalid("Copy a round identifier from --find.")
            url = PREFIX + args.round
        else:
            # The sitemap uses ASCII slugs even for programmes such as Ngā Toi Māori.
            words = set(search_words(args.find))
            if not any(c.isalnum() for c in args.find) or not words or not all(re.fullmatch("[a-z0-9]+", word) for word in words):
                raise Invalid("Use words or years, e.g. Ngā Toi Māori or 2021/22.")
        doc = fetch_reply(url)
        skipped = []
        if args.round:
            row = statistics(doc, url)
            rows = [row]
            latest, note, total = row["results_posted"], ROUND_NOTE, 1
            partial = None in row.values()
        else:
            entries, skipped = index(doc)
            rows = [entry for entry in entries if words.issubset(search_words(entry["round"]))]
            latest = max((entry["page_modified"] for entry in rows), default=None)
            note, total, partial = INDEX_NOTE, len(entries) + len(skipped), bool(skipped)
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=latest)
        meta.update(total=total, returned=len(rows), paging_complete=True, partial=partial, note=note,
                    skipped_count=len(skipped), skipped=skipped)
        if not rows and skipped:
            return error_envelope(6, "No verified match in incomplete sitemap.", meta)
        if not rows:
            return error_envelope(2, "No matching funding round identifiers in this sitemap.", meta)
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), provenance(url, OWNER))
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        return error_envelope(code, f"Network error accessing Creative NZ: {exc}", provenance(url, OWNER),
                              retry_after=exc.retry_after)
    except (ValueError, ET.ParseError):
        return error_envelope(6, "Missing or changed sitemap, round page or structured grant statistics.",
                              provenance(url, OWNER))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = run(argv)
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif "error" in out:
        print(out["error"]["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print(OWNER, m["source_url"], "retrieved", m["retrieved_at"])
        print(m["returned"], "of", m["total"], m["note"])
        if m["skipped"]:
            print("Skipped", m["skipped_count"], "sitemap entries", m["skipped"])
        for row in out["results"]:
            if "round" in row:
                print(row["round"], "modified", row["page_modified"], row["url"])
            else:
                print(row["title"], "results posted", row["results_posted"])
                if "participants_selected" in row:
                    print("Participants selected", row["participants_selected"], "for cohort", row["cohort_year"])
                for label, key in FIELDS.items():
                    print(label, row[key] if row[key] is not None else "unknown")
    return out.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
