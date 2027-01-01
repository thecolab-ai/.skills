#!/usr/bin/env python3
"""Search NZCB's public business index or read a builder's advertised services."""
import argparse
from collections import Counter
from datetime import datetime
import html
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402
import nztime  # noqa: E402

HOST = "www.nzcb.nz"
ROOT = f"https://{HOST}"
BASE = ROOT + "/find-your-builder/"
PROFILES = ROOT + "/businesses/"
OWNER = "New Zealand Certified Builders Association"
LICENCE = "No open licence found. NZCB prohibits using directory contact details for sales or marketing."
NOTE = ("Public directory only. Current membership, licensing, availability and completeness unknown. "
        "No sales or marketing.")
PAGE_SIZE = 10
SLUG = r"[a-z0-9][a-z0-9-]{0,159}"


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


def require(ok):
    if not ok:
        raise ValueError("Unexpected NZCB directory data.")


def clean(text):
    require(isinstance(text, str))
    name = " ".join(html.unescape(text).split())
    require(name and not re.search(r"[<>@\ufffd]|https?://", name, re.I))
    return name


def matches(data):
    require(isinstance(data, list) and len(data) <= PAGE_SIZE)
    candidates, skipped = [], []
    for pos, item in enumerate(data, 1):
        label = f"result {pos}"
        try:
            require(isinstance(item, dict))
            name = clean(item.get("title"))
            label += " (" + name + ")"
            require(item.get("type") == "post" and item.get("subtype") == "businesses")
            url = item.get("url")
            require(isinstance(url, str) and url.startswith(PROFILES))
            match = re.fullmatch(f"({SLUG})/", url[len(PROFILES):])
            require(match)
            candidates.append((label, dict(name=name, slug=match[1], url=url)))
        except ValueError:
            skipped.append(label)
    counts = Counter(row["slug"] for _, row in candidates)
    rows = []
    for label, row in candidates:
        if counts[row["slug"]] > 1:
            skipped.append(label)
        else:
            rows.append(row)
    require(rows or not data)
    return rows, skipped


def profile(page, slug):
    url = PROFILES + slug + "/"
    require(page.count("</html>") == 1 and page.count("</main>") == 1 and "\ufffd" not in page
            and not re.search(r'rel=["\x27]next', page, re.I))
    require(re.findall(r'<meta property="og:url" content="([^"]+)"', page) == [url])
    title, = re.findall(r'<meta property="og:title" content="([^"]+) \| New Zealand Certified Builders"', page)
    stamp, = re.findall(r'<meta property="article:published_time" content="([^"]+)"', page)
    published = datetime.fromisoformat(stamp)
    require(published.tzinfo and published <= nztime.now())
    before, after = page.split(">Areas Covered</p>")
    field = re.search(r'<div class="jet-listing-dynamic-field__content"\s*>(.*?)</div>', after, re.S)
    require(field and field.start() < 800 and "jet-listing-dynamic-field__content" not in after[:field.start()])
    values = re.findall(r"<span>([^<>]*)</span>", field[1])
    require(values and not re.sub(r"<span>[^<>]*</span>", "", field[1]).strip())
    areas = [] if values == [""] else [clean(v) for v in values]
    services = [clean(v) for v in re.findall(r'<span class="jet-listing-dynamic-terms__link">([^<>]+)</span>', before)]
    require(len(set(areas)) == len(areas) and len(set(services)) == len(services))
    require(len(services) == page.count("jet-listing-dynamic-terms__link"))
    if services:
        require(before.count("jet-listing-dynamic-terms__delimiter") == len(services) - 1
                and before.count("jet-listing-dynamic-terms__prefix") == 1)
    else:
        require("jet-listing-dynamic-terms" not in before)
    return stamp, dict(name=clean(title), slug=slug, url=url, areas=areas or None, services=services or None)


def fetch_reply(url, *, search):
    body, content_type, final = nzfetch.fetch_bytes(
        url, allowed_hosts={HOST}, timeout=18, max_bytes=850_000,
        expect_json=search, accept="application/json,*/*" if search else "*/*")
    requested, actual = urlsplit(url), urlsplit(final)
    if (actual.scheme != "https" or actual.hostname != HOST or actual.port not in (None, 443)
            or actual.path.removesuffix("/") != requested.path.removesuffix("/")
            or sorted(parse_qsl(actual.query, keep_blank_values=True, errors="strict"))
            != sorted(parse_qsl(requested.query, keep_blank_values=True, errors="strict"))):
        raise ValueError("Redirect changed the requested page or search parameters")
    if not search:
        return body.decode("utf-8", "replace")
    if content_type.partition(";")[0].strip().lower() != "application/json":
        raise ValueError("Expected a JSON response")
    reply = json.loads(body.decode("utf-8"))
    if isinstance(reply, dict) and isinstance(reply.get("data"), dict):
        status = reply["data"].get("status")
        if status in (401, 403, 429):
            raise nzfetch.Blocked(f"WordPress denied access ({status})")
        if type(status) is int and 500 <= status < 600:
            raise nzfetch.FetchError(f"WordPress unavailable ({status})")
    return reply


def run(argv):
    meta = provenance(BASE, OWNER, licence=LICENCE)
    try:
        parser = Parser(description=__doc__, allow_abbrev=False)
        commands = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
        search = commands.add_parser("search", allow_abbrev=False)
        search.add_argument("words")
        search.add_argument("--page", type=int, default=1)
        search.add_argument("--plain", action="store_true",
                            help="fold case and accents, remove quotes and replace dashes with spaces")
        detail = commands.add_parser("profile", allow_abbrev=False)
        detail.add_argument("slug")
        for cmd in (search, detail):
            cmd.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        if args.command == "search":
            words = plain(args.words) if args.plain else " ".join(args.words.split())
            if not 2 <= len(words) <= 80 or not any(c.isalnum() for c in words) or args.page < 1:
                raise Invalid("Supply 2–80 search characters and a positive page number.")
            url = ROOT + "/wp-json/wp/v2/search?" + urlencode(dict(
                search=words, subtype="businesses", per_page=PAGE_SIZE, page=args.page))
            meta = provenance(url, OWNER, licence=LICENCE)
            data = fetch_reply(url, search=True)
            if data == [] and args.page > 1:
                raise Invalid("No profiles returned on this search page. Membership unknown.")
            rows, skipped = matches(data)
            meta = provenance(url, OWNER, licence=LICENCE)
            meta.update(page=args.page, page_size=PAGE_SIZE, total=None, partial=True, paging_complete=False,
                        skipped_count=len(skipped), skipped=skipped,
                        note="One page of search matches. Total and data date unknown. " + NOTE)
            if skipped:
                meta["note"] += f" Skipped {len(skipped)} unverifiable profiles: " + ", ".join(skipped)
            if not rows:
                meta["note"] += " No profiles listed. Membership unknown."
        else:
            if not re.fullmatch(SLUG, args.slug):
                raise Invalid("Use the profile slug returned by search.")
            url = PROFILES + args.slug + "/"
            meta = provenance(url, OWNER, licence=LICENCE)
            stamp, row = profile(fetch_reply(url, search=False), args.slug)
            rows = [row]
            meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
            meta.update(total=1, paging_complete=True,
                        note="Profile publication only. Empty areas or services are unknown. " + NOTE)
        meta.update(returned=len(rows))
        return result_envelope(rows, meta)
    except Invalid as exc:
        return error_envelope(2, str(exc), meta)
    except nzfetch.UnexpectedReply as exc:
        return error_envelope(6, str(exc), meta)
    except nzfetch.FetchError as exc:
        return error_envelope(4 if isinstance(exc, nzfetch.Blocked) else 5, str(exc), meta,
                              retry_after=getattr(exc, "retry_after", None))
    except ValueError as exc:
        return error_envelope(6, f"Could not verify NZCB response: {exc}", meta)


def main(argv):
    out = run(argv)
    error = out.get("error")
    if "--json" in argv:
        print(json.dumps(out, ensure_ascii=False))
    elif error:
        print(error["message"], file=sys.stderr)
    else:
        m = out["meta"]
        print(OWNER, LICENCE, m["source_url"], m["retrieved_at"], m["note"], sep="\n")
        if "page" in m:
            print("Page", m["page"], "returned", m["returned"])
        else:
            print("Profile published", m["latest_data"])
        for row in out["results"]:
            print(row["name"], row["slug"], row["url"], sep=" | ")
            if "areas" in row:
                print("Areas", ", ".join(row["areas"] or ["unknown"]))
                print("Services", ", ".join(row["services"] or ["unknown"]))
    return error["code"] if error else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
