#!/usr/bin/env python3
"""Read the NZ Film Commission filmography or one production's credits."""
import argparse
from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

from provenance import error_envelope, provenance, result_envelope

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import nzfetch

SITE = "https://www.nzfilm.co.nz"
API = SITE + "/api/search/films"
FILMS = SITE + "/films/"
OWNER = "New Zealand Film Commission"
RIGHTS = "Copyright New Zealand Film Commission. No open licence identified."
FETCH = dict(allowed_hosts={"www.nzfilm.co.nz"}, timeout=14, max_bytes=2_000_000)
SLUG = r"[^\W_][\w-]{0,239}"
NOTE = ("Keyword results can match other fields besides titles. Search refresh unknown. "
        "Production years may be prospective. Watch flags do not verify availability.")


class Invalid(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Invalid(message)


def text(value):
    if not isinstance(value, str) or not value.strip() or "\ufffd" in value:
        raise ValueError("Blank or invalid film field")
    return " ".join(html.unescape(value).split())


def result(item):
    url = text(item["url"])
    slug = url.removeprefix(FILMS)
    if not url.startswith(FILMS) or not re.fullmatch(SLUG, slug):
        raise ValueError("Unexpected film URL")
    row = dict(title=text(item["title"]), url=url, slug=slug, watch_tag=item["availableToWatch"])
    if type(row["watch_tag"]) is not bool:
        raise ValueError("Invalid watch flag")
    for key in ("productionYear", "format", "region", "genre"):
        row["production_year" if key == "productionYear" else key] = None if item[key] is None else text(item[key])
    if row["production_year"] and not re.fullmatch(r"[0-9]{4}", row["production_year"]):
        raise ValueError("Unrecognised production year")
    return row


def check_url(requested, final):
    # Compare decoded parameters, including blank filters and repeated values.
    def identity(url):
        parts = urlsplit(url)
        path = unquote(parts.path, errors="strict").removesuffix("/")
        return (parts.scheme, parts.netloc.lower(), path,
                parse_qs(parts.query, keep_blank_values=True, errors="strict"))

    if identity(requested) != identity(final):
        raise ValueError("Source changed the requested page or search")


def search(payload, query, page):
    info, items = payload["meta"]["pagination"], payload["data"]
    if payload.get("error") or payload.get("errors"):
        raise ValueError("Film search reported an error")
    total, last = info["total"], info["total_pages"]
    counters = ("total", "total_pages", "count", "per_page", "current_page")
    if (not isinstance(items, list) or any(type(info[key]) is not int for key in counters)
            or total < 0 or last != (total + 19) // 20):
        raise ValueError("Invalid film count")
    if not total and (items or info["links"] != {} or set(payload) != {"data", "meta"}
                      or set(payload["meta"]) != {"pagination"} or set(info) != {*counters, "links"}):
        raise ValueError("Contradictory empty film response")
    if page > max(1, last):
        raise Invalid(f"No such filmography page ({total} results, {last} pages)")
    if (info["current_page"] != page or info["per_page"] != 20 or info["count"] != len(items)
            or len(items) != min(20, total - (page - 1) * 20)):
        raise ValueError("Missing or incomplete film page")
    links = info["links"]
    if not isinstance(links, dict):
        raise ValueError("Invalid pagination links")
    for field, rank in (("next", page + 1), ("previous", page - 1)):
        if 1 <= rank <= last:
            link = text(links[field])
            params = {"pg": rank}
            if query:
                params["q"] = query
            check_url(API + "?" + urlencode(params), link)
        elif field in links:
            raise ValueError("Unexpected pagination link")
    rows, skipped, seen = [], [], set()
    for index, item in enumerate(items, 1):
        try:
            row = result(item)
            if row["slug"] in seen:
                raise ValueError("Repeated film")
        except (ValueError, KeyError, TypeError) as exc:
            title = item.get("title") if isinstance(item, dict) else None
            label = f"row {index}"
            if isinstance(title, str) and title.strip():
                label += " " + " ".join(title.split())
            skipped.append(f"{label} ({exc})")
            continue
        seen.add(row["slug"])
        rows.append(row)
    if items and not rows:
        raise ValueError(f"No readable films: {skipped[0]}")
    warning = NOTE if total else "No films listed. Catalogue coverage unknown. " + NOTE
    if skipped:
        warning += f" Skipped {len(skipped)}: " + ", ".join(skipped)
    return rows, dict(total=total, page=page, pages=last, next_page=page + 1 if page < last else None,
                      paging_complete=page >= last, partial=last > 1 or bool(skipped),
                      skipped=len(skipped), warning=warning)


def detail(source, url):
    source = re.sub(r"<!--.*?(?:-->|\Z)", "", source, flags=re.S)
    if (f'<link href="{url}" rel="canonical">' not in source or "</html>" not in source
            or "\ufffd" in source):
        raise ValueError("Wrong or incomplete film page")
    title, = re.findall(r"<h1[^>]*>([^<]+)</h1>", source)
    stamp, = re.findall(r'"dateModified":"([^"]+)"', source)
    modified = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if modified.tzinfo is None or modified > datetime.now(timezone.utc):
        raise ValueError("Unverified page edit time")
    block = source.split("</h1>", 1)[1].split("<picture", 1)[0]
    group, = re.findall(r'<div class="divided-data-points">(.*?)</div>', block, re.S)
    facts = [text(s) for s in re.findall(r'<span class="datum">([^<]+)</span>', group)]
    if not facts or len(facts) != group.count("<span"):
        raise ValueError("Unexpected film metadata")
    runtimes = [s for s in facts if re.fullmatch(r"\d+(?:\.\d+)? minutes?", s)]
    if len(runtimes) > 1:
        raise ValueError("Ambiguous runtime")
    parts = re.split(r'<h3 class="body-big">([^<]+)</h3>', source)
    credits = {}
    for raw, section in zip(parts[1::2], parts[2::2]):
        heading = text(raw)
        group, = re.findall(r'^\s*</div>\s*<div class="sm:col-span-8">\s*<div class="flex flex-wrap gap-2">(.*?)</div>\s*</div>\s*</div>', section, re.S)
        names = re.findall(r'<div class="tag[^"]*">\s*<span>([^<]+)</span>'
                           r'(?:\s*(?:<br\s*/?>\s*)?<span class="sub-text">([^<]*)</span>)?\s*(?=</div>|$)', group.strip(), re.S)
        if not names or len(names) != group.count('<div class="tag') or heading in credits:
            raise ValueError("Incomplete credit group")
        credits[heading] = []
        for name, role in names:
            role = " ".join(html.unescape(role).split()).lstrip("| ")
            credits[heading].append(dict(name=text(name), role=role or None))
    if sum(map(len, credits.values())) != len(re.findall(r'<div class="tag (?:compact)?">\s*<span>', source)):
        raise ValueError("Unrecognised credits")
    row = dict(title=text(title), url=url, production_details=facts,
               runtime=runtimes[0] if runtimes else None, credits=credits or None)
    return [row], dict(latest_data=stamp, total=1, paging_complete=True, partial=False,
                       warning="Page modification time only. Missing credits and runtimes unknown. "
                               "Runtime scope for series is unspecified. No release or streaming confirmation.")


def lookup(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="action", required=True)
    find = sub.add_parser("search")
    find.add_argument("keyword", nargs="?", help="Filmography keyword or omit to browse")
    find.add_argument("--page", type=int, default=1)
    show = sub.add_parser("show")
    show.add_argument("slug", help="Exact slug from search")
    for cmd in (find, show):
        cmd.add_argument("--json", action="store_true")
    url = API
    retry = None
    try:
        args = parser.parse_args(argv)
        if args.action == "search":
            query = args.keyword.strip() if args.keyword is not None else None
            if args.page < 1 or (query is not None and not 1 <= len(query) <= 120):
                raise Invalid("Use a positive page and a keyword of 1–120 characters or omit it")
            params = {"q": query} if query else {}
            if args.page > 1:
                params["pg"] = args.page
            url += "?" + urlencode(params) if params else ""
            raw, _, final = nzfetch.fetch_bytes(url, accept="application/json,*/*", expect_json=True, **FETCH)
            check_url(url, final)
            rows, info = search(json.loads(raw.decode("utf-8")), query, args.page)
        else:
            if not re.fullmatch(SLUG, args.slug):
                raise Invalid("Use a slug from search")
            url = FILMS + quote(args.slug)
            raw, _, final = nzfetch.fetch_bytes(url, expect_json=False, **FETCH)
            check_url(url, final)
            rows, info = detail(raw.decode("utf-8"), FILMS + args.slug)
        meta = provenance(url, OWNER, licence=RIGHTS)
        meta.update(info, returned=len(rows))
        return result_envelope(rows, meta)
    except Invalid as exc:
        code, message = 2, str(exc)
    except nzfetch.FetchError as exc:
        code = 4 if isinstance(exc, nzfetch.Blocked) else 5
        message, retry = str(exc), exc.retry_after
        if args.action == "show" and exc.status == 404 and not exc.limited:
            code, message = 2, "Film not found (HTTP 404). Use a slug from search."
    except (ValueError, KeyError, TypeError) as exc:
        code, message = 6, f"Could not verify filmography records: {exc}"
    return error_envelope(code, message, provenance(url, OWNER), retry_after=retry)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    data = lookup(argv)
    meta = data["meta"]
    if "--json" in argv:
        print(json.dumps(data, ensure_ascii=False))
    elif "error" in data:
        print(data["error"]["message"], file=sys.stderr)
    else:
        print(OWNER, meta["source_url"], "retrieved", meta["retrieved_at"])
        print(meta["warning"])
        if "page" in meta:
            print("Page {page} of {pages}, {returned} of {total}".format(**meta))
        else:
            print("Page modified", meta["latest_data"])
        for row in data["results"]:
            if "slug" in row:
                print(" | ".join(row[k] or "unknown" for k in ("title", "format", "production_year", "genre", "region")),
                      "| watch tag", row["watch_tag"], "|", row["slug"], row["url"])
            else:
                print(row["title"], *row["production_details"], sep=" | ")
                for group, credits in (row["credits"] or {}).items():
                    print(group, ", ".join(c["name"] + (f" ({c['role']})" if c["role"] else "") for c in credits))
    return data.get("error", {}).get("code", 0)


if __name__ == "__main__":
    raise SystemExit(main())
