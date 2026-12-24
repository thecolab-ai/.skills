#!/usr/bin/env python3
"""Read the Business Tasmania funding finder or one listed program."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlencode

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

OWNER = "Business Tasmania"
FINDER = "https://www.business.tas.gov.au/grants-tasmania/business-grants"
PROGRAMS = "https://www.business.tas.gov.au/grants-tasmania/grants/"
SEARCH = "https://dxp-au-search.funnelback.squiz.cloud/s/search.html"
LICENCE = "© Tasmanian Government. Non-commercial reproduction with acknowledgement of owner and source."
NOTICE = ("Published information only. Current availability, eligibility and remaining funding unknown. "
          "Amounts in AUD unless specified. No time zone assumed for unspecified deadlines.")


class InputError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InputError(message)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def search_url(query, page):
    params = dict(collection="stgro~sp-bustasv2", profile="bustasv2", num_ranks=10, form="test_bt",
                  query=query or "!padrenull", smeta_GrantFinder_sand="yes")
    if page > 1:
        params["start_rank"] = 10 * (page - 1) + 1
    return SEARCH + "?" + urlencode(params)


def listing(source, query, page):
    if not source.rstrip().endswith("</div>") or "\ufffd" in source:
        raise ValueError("Incomplete search response")
    echo, = re.findall(r'<input[^>]*name="query"[^>]*value="([^"]*)"', source)
    if html.unescape(echo) != query:
        raise ValueError("Finder returned a different query")
    counts, = re.findall(r"(\d+) - (\d+) of (\d+) results?\b", text(source))
    start, end, total = map(int, counts)
    if not total:
        raise InputError("No matching programs in the finder")
    if 10 * (page - 1) >= total:
        raise InputError("Page beyond the finder results")
    if start != 10 * (page - 1) + 1 or end != min(total, page * 10):
        raise ValueError("Finder ignored page or changed range")
    articles = re.findall(r'<article data-fb-result="([^"]+)"[^>]*>(.*?)</article>', source, re.S)
    if len(articles) != end - start + 1 or len(articles) != source.count("<article"):
        raise ValueError("Missing or incomplete results")
    rows = []
    for url, card in articles:
        title, = re.findall(r'<h3 class="result__title">(.*?)</h3>', card, re.S)
        summary, = re.findall(r'<div class="result__desc listing-item__summary"[^>]*>(.*?)</div>', card, re.S)
        types = [text(s) for s in re.findall(r'<span class="fb-pill fb-pill--grant-type">(.*?)</span>', card, re.S)]
        slug = url.removeprefix(PROGRAMS)
        if (not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", slug) or url != PROGRAMS + slug
                or f'href="{url}"' not in title or not text(title) or not text(summary) or not types):
            raise ValueError("Unexpected program link or fields")
        rows.append(dict(title=text(title), program=slug, funding_types=types, summary=text(summary), url=url))
    if len({r["url"] for r in rows}) != len(rows):
        raise ValueError("Repeated result")
    return rows, total


def program(source, slug):
    url = PROGRAMS + slug
    if ('</html>' not in source or "\ufffd" in source or f'property="og:url" content="{url}"' not in source):
        raise ValueError("Unverified program page")
    stamp, = re.findall(r'property="article:modified_time" content="([^"]+)"', source)
    modified = datetime.fromisoformat(stamp)
    if modified.tzinfo is None or modified > datetime.now(timezone.utc):
        raise ValueError("Invalid program modification date")
    main, = re.findall(r'<main\b[^>]*>(.*?)</main>', source, re.S)
    if 'Back to Grant Finder' not in text(main):
        raise ValueError("Missing finder link")
    title, content = re.split(r"</h1>", main.split('<div class="pl-footer-cta"')[0])
    paragraphs = [text(part) for part in re.split(r"</(?:p|li|h[2-4])>", content) if text(part)]
    if not text(title) or not paragraphs or "<script" in content:
        raise ValueError("Missing title or changed program content")
    return [dict(title=text(title), program=slug, url=url, published_text=paragraphs)], stamp


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = Parser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--search", help="Keyword for the funding finder")
    group.add_argument("--program", help="Exact program identifier returned by the finder")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    url, retry, stamp = FINDER, None, None
    try:
        args = parser.parse_args(argv)
        if args.program is not None:
            if args.page != 1 or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,180}", args.program):
                raise InputError("Use a program identifier from the finder, without paging")
            url = PROGRAMS + args.program
            source = nzfetch.fetch_text(url, allowed_hosts={"www.business.tas.gov.au"}, timeout=12, max_bytes=600_000)
            rows, stamp = program(source, args.program)
            total = pages = 1
        else:
            query = (args.search or "").strip()
            if (args.search is not None and not re.fullmatch(r"[\w][\w '-]{0,79}", query)) or not 1 <= args.page <= 100:
                raise InputError("Supply plain search words and a page number from 1 to 100")
            url = search_url(query, args.page)
            source = nzfetch.fetch_text(url, allowed_hosts={"dxp-au-search.funnelback.squiz.cloud"},
                                        timeout=12, max_bytes=450_000)
            rows, total = listing(source, query, args.page)
            pages = (total + 9) // 10
        meta = provenance(url, OWNER, licence=LICENCE, latest_data=stamp)
        meta.update(finder=FINDER, page=args.page, pages=pages, listed=total, returned=len(rows),
                    paging_complete=pages == 1, next_page=args.page + 1 if args.page < pages else None,
                    warning=NOTICE, page_modified=stamp)
    except InputError as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = f"Fetch failed: {exc}", exc.retry_after
    except ValueError as exc:
        code, message = 6, f"Unverified funding data: {exc}"
    else:
        if args.json:
            print(json.dumps(result_envelope(rows, meta), ensure_ascii=False))
        else:
            print(OWNER, meta["retrieved_at"], LICENCE, sep=" | ")
            print(url, "modified", stamp or "unknown")
            print(f"Page {args.page}/{pages}, {len(rows)} of {total} listings", NOTICE)
            for row in rows:
                print(row["title"], row["program"], row["url"], sep=" | ")
                if args.program:
                    print(*row["published_text"], sep="\n")
                else:
                    print(", ".join(row["funding_types"]), row["summary"], sep=" | ")
        return 0
    if "--json" in argv:
        print(json.dumps(error_envelope(code, message, provenance(url, OWNER), retry_after=retry)))
    else:
        print(message, file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
