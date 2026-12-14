#!/usr/bin/env python3
"""Read-only CLI for Public Trust NZ grant search."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import pathlib
import re
import sys
import textwrap
import urllib.parse
from html.parser import HTMLParser
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE_URL = "https://www.publictrust.co.nz"
GRANTS_URL = f"{BASE_URL}/grants/"
USER_AGENT = "thecolab-ai-public-trust-grants/1.0 (+https://github.com/thecolab-ai/.skills)"
DEFAULT_TIMEOUT = 10
MAX_HITS = 50
ALGOLIA_APP_ID = "00GCMOPT4B"
ALGOLIA_HOST = f"{ALGOLIA_APP_ID.lower()}-dsn.algolia.net"


class UpstreamError(RuntimeError):
    pass


class SourceSchemaError(RuntimeError):
    pass


def fetch_text(url: str, timeout: int = DEFAULT_TIMEOUT) -> str:
    try:
        return nzfetch.fetch_text(
            url,
            timeout=timeout,
            accept="text/html,application/json",
            allowed_hosts=["www.publictrust.co.nz"],
        )
    except nzfetch.FetchError as exc:
        raise UpstreamError(f"Could not fetch {url}: {exc}") from exc


def fetch_json(url: str, payload: dict[str, Any], app_id: str, api_key: str, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    try:
        return nzfetch.fetch_json(
            url,
            timeout=timeout,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Algolia-Application-Id": app_id,
                "X-Algolia-API-Key": api_key,
            },
            allowed_hosts=[ALGOLIA_HOST],
        )
    except nzfetch.FetchError as exc:
        raise UpstreamError(f"Could not query Public Trust Algolia search: {exc}") from exc


def _extract_config_value(page: str, name: str) -> str:
    match = re.search(rf"""["']?{re.escape(name)}["']?\s*:\s*["']([^"']+)["']""", page)
    if not match:
        raise UpstreamError(f"Public Trust page did not expose expected {name} search configuration")
    return match.group(1)


def load_config(timeout: int = DEFAULT_TIMEOUT) -> dict[str, str]:
    """Load the public Algolia search config from the grants page.

    The API key is a browser search-only key already published in the Nuxt payload; this skill
    fetches it dynamically instead of committing it.
    """

    page = fetch_text(GRANTS_URL, timeout=timeout)
    config = {
        "app_id": _extract_config_value(page, "algoliaAppId"),
        "api_key": _extract_config_value(page, "algoliaApiKey"),
        "index": _extract_config_value(page, "algoliaGrantsIndex"),
        "alphabetical_index": _extract_config_value(page, "algoliaGrantsAlphabeticalReplica"),
    }
    if config["app_id"].upper() != ALGOLIA_APP_ID:
        raise UpstreamError(
            "Public Trust Algolia application ID changed; review the outbound allowlist before querying it"
        )
    return config


def validate_algolia_response(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, dict):
        raise SourceSchemaError(
            f"Unexpected Public Trust Algolia response: expected object, got {type(data).__name__}"
        )
    if "hits" not in data or not isinstance(data["hits"], list):
        raise SourceSchemaError("Unexpected Public Trust Algolia response: missing or non-list 'hits' field")
    hits = data["hits"]
    if any(not isinstance(hit, dict) for hit in hits):
        raise SourceSchemaError("Unexpected Public Trust Algolia response: 'hits' entries must be objects")
    if "facets" in data and data["facets"] is not None and not isinstance(data["facets"], dict):
        raise SourceSchemaError("Unexpected Public Trust Algolia response: 'facets' field must be an object")
    for field in ("nbHits", "nbPages", "page"):
        if (
            field in data
            and data[field] is not None
            and (isinstance(data[field], bool) or not isinstance(data[field], int))
        ):
            raise SourceSchemaError(f"Unexpected Public Trust Algolia response: '{field}' field must be an integer")
    return hits


def algolia_query(
    payload: dict[str, Any],
    timeout: int = DEFAULT_TIMEOUT,
    config: dict[str, str] | None = None,
) -> dict[str, Any]:
    cfg = config if config is not None else load_config(timeout=timeout)
    body_payload = dict(payload)
    index = urllib.parse.quote(body_payload.pop("_index", cfg["index"]), safe="")
    url = f"https://{ALGOLIA_HOST}/1/indexes/{index}/query"
    data = fetch_json(url, body_payload, cfg["app_id"], cfg["api_key"], timeout=timeout)
    validate_algolia_response(data)
    return data


def normalise_hit(hit: dict[str, Any]) -> dict[str, Any]:
    uri = hit.get("uri") or ""
    source_url = urllib.parse.urljoin(BASE_URL, uri) if uri else None
    return {
        "title": hit.get("title"),
        "source_url": source_url,
        "uri": uri or None,
        "excerpt": hit.get("excerpt"),
        "grant_type": hit.get("grant_type") or [],
        "regions": hit.get("grants_regions") or [],
        "sectors": hit.get("sectors") or [],
        "applications_open_now": bool(hit.get("applications_open_now")),
        "applications_open_date": hit.get("applications_open_date"),
        "object_id": hit.get("objectID"),
    }


def _algolia_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def build_filters(args: argparse.Namespace) -> str | None:
    filters: list[str] = []
    if args.type:
        filters.append(f"grant_type:{_algolia_quote(args.type)}")
    if args.region:
        filters.append(f"grants_regions:{_algolia_quote(args.region)}")
    if args.sector:
        filters.append(f"sectors:{_algolia_quote(args.sector)}")
    if args.open_now:
        filters.append("applications_open_now:true")
    return " AND ".join(filters) if filters else None


def command_search(args: argparse.Namespace) -> dict[str, Any]:
    per_page = max(1, min(args.limit, MAX_HITS))
    config = load_config(timeout=args.timeout)
    payload: dict[str, Any] = {
        "query": args.query or "",
        "hitsPerPage": per_page,
        "page": max(0, args.page),
        "facets": ["grant_type", "grants_regions", "sectors", "applications_open_now"],
    }
    filters = build_filters(args)
    if filters:
        payload["filters"] = filters
    if not args.query:
        payload["_index"] = config["alphabetical_index"]
    data = algolia_query(payload, timeout=args.timeout, config=config)
    hits = validate_algolia_response(data)
    return {
        "source": "public_trust_algolia",
        "source_url": GRANTS_URL,
        "query": args.query or "",
        "filters": {"type": args.type, "region": args.region, "sector": args.sector, "open_now": args.open_now},
        "page": data.get("page"),
        "pages": data.get("nbPages"),
        "total": data.get("nbHits"),
        "grants": [normalise_hit(hit) for hit in hits],
        "facets": data.get("facets") or {},
    }


def command_facets(args: argparse.Namespace) -> dict[str, Any]:
    """Derive available facets from public hits.

    The Public Trust index responds to facet filter expressions but did not return facet
    aggregations in recon, so this command counts the small public result set client-side.
    """

    config = load_config(timeout=args.timeout)
    first = algolia_query(
        {"_index": config["alphabetical_index"], "query": "", "hitsPerPage": 100, "page": 0},
        timeout=args.timeout,
        config=config,
    )
    hits = list(validate_algolia_response(first))
    pages = int(first.get("nbPages") or 1)
    for page in range(1, min(pages, 20)):
        data = algolia_query(
            {"_index": config["alphabetical_index"], "query": "", "hitsPerPage": 100, "page": page},
            timeout=args.timeout,
            config=config,
        )
        hits.extend(validate_algolia_response(data))
    facets: dict[str, dict[str, int]] = {
        "grant_type": {},
        "grants_regions": {},
        "sectors": {},
        "applications_open_now": {},
    }
    for hit in hits:
        for source_key, values in (
            ("grant_type", hit.get("grant_type") or []),
            ("grants_regions", hit.get("grants_regions") or []),
            ("sectors", hit.get("sectors") or []),
        ):
            for value in values:
                facets[source_key][value] = facets[source_key].get(value, 0) + 1
        open_key = "true" if hit.get("applications_open_now") else "false"
        facets["applications_open_now"][open_key] = facets["applications_open_now"].get(open_key, 0) + 1
    return {"source": "public_trust_algolia", "source_url": GRANTS_URL, "total_sampled": len(hits), "facets": facets}


class MainTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0
        self.meta_description: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if attr_map.get("name", "").lower() == "description" and self.meta_description is None:
                desc = " ".join(html_lib.unescape(attr_map.get("content", "")).split())
                if desc:
                    self.meta_description = desc
        if tag in {"script", "style", "svg", "nav", "footer"}:
            self.skip += 1
        if tag in {"p", "li", "h1", "h2", "h3", "br"} and not self.skip:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "svg", "nav", "footer"} and self.skip:
            self.skip -= 1
        if tag in {"p", "li", "h1", "h2", "h3"} and not self.skip:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            text = " ".join(data.split())
            if text:
                self.parts.append(text + " ")

    def text(self) -> str:
        raw = "".join(self.parts)
        raw = html_lib.unescape(raw)
        lines = [" ".join(line.split()) for line in raw.splitlines()]
        lines = [line for line in lines if line]
        return "\n".join(lines)


def parse_detail_html(page: str, url: str, *, max_chars: int = 5000) -> dict[str, Any]:
    title = None
    title_match = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, flags=re.I | re.S)
    if title_match:
        title = " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", title_match.group(1))).split()) or None
    parser = MainTextParser()
    parser.feed(page)
    text = parser.text()
    # Keep detail output useful but bounded.
    bound = max(500, max_chars)
    if len(text) > bound:
        text = text[:bound].rsplit("\n", 1)[0] + "\n…"
    return {
        "source": "public_trust_grant_page",
        "source_url": url,
        "title": title,
        "description": parser.meta_description,
        "text": text,
    }


def command_detail(args: argparse.Namespace) -> dict[str, Any]:
    slug_or_url = args.slug_or_url.strip()
    if slug_or_url.startswith("http://") or slug_or_url.startswith("https://"):
        url = slug_or_url
    else:
        slug = slug_or_url.strip("/")
        if slug.startswith("grants/"):
            slug = slug.split("/", 1)[1]
        if not slug or "/" in slug or slug in {".", ".."}:
            raise ValueError(f"invalid grant slug {slug_or_url!r}")
        url = f"{BASE_URL}/grants/{urllib.parse.quote(slug, safe='')}/"
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").lower() != "www.publictrust.co.nz":
        raise ValueError("grant URL must use the declared Public Trust HTTPS host")
    page = fetch_text(url, timeout=args.timeout)
    return parse_detail_html(page, url, max_chars=args.max_chars)


def print_human_search(data: dict[str, Any]) -> None:
    print(f"Public Trust grants: {data.get('total')} result(s), page {(data.get('page') or 0) + 1}/{data.get('pages')}")
    for grant in data["grants"]:
        print(f"\n- {grant['title']}")
        if grant["excerpt"]:
            print(textwrap.shorten(grant["excerpt"], width=220, placeholder="…"))
        tags = []
        for key in ("grant_type", "regions", "sectors"):
            if grant[key]:
                tags.append(f"{key}: {', '.join(grant[key])}")
        tags.append(f"applications open now: {grant['applications_open_now']}")
        print("  " + " | ".join(tags))
        if grant["source_url"]:
            print(f"  {grant['source_url']}")


def print_human_facets(data: dict[str, Any]) -> None:
    for facet, values in sorted(data.get("facets", {}).items()):
        print(f"{facet}:")
        for value, count in sorted(values.items(), key=lambda item: (-item[1], item[0])):
            print(f"  {value}: {count}")


def print_human_detail(data: dict[str, Any]) -> None:
    print(data.get("title") or data["source_url"])
    if data.get("description"):
        print("\n" + data["description"])
    print(f"\nSource: {data['source_url']}\n")
    print(data.get("text") or "No readable page text found.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search Public Trust NZ public grant and scholarship listings.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="Network timeout in seconds (default: 10)")
    sub = parser.add_subparsers(dest="command", required=True)

    search = sub.add_parser("search", help="Search grant listings")
    search.add_argument("query", nargs="?", default="", help="Keyword query, e.g. community, education, scholarship")
    search.add_argument("--type", choices=["individual", "organisation"], help="Filter by grant type")
    search.add_argument("--region", help="Filter by grants_regions facet slug")
    search.add_argument("--sector", help="Filter by sectors facet slug")
    search.add_argument("--open-now", action="store_true", help="Only include grants marked applications_open_now")
    search.add_argument("--limit", type=int, default=10, help="Results per page, max 50")
    search.add_argument("--page", type=int, default=0, help="Zero-based result page")
    search.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    search.set_defaults(func=command_search, human=print_human_search)

    facets = sub.add_parser("facets", help="List available filter facet values and counts")
    facets.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    facets.set_defaults(func=command_facets, human=print_human_facets)

    detail = sub.add_parser("detail", help="Fetch readable text from a public grant detail page")
    detail.add_argument("slug_or_url", help="Grant slug, /grants/... path, or full Public Trust grant URL")
    detail.add_argument("--max-chars", type=int, default=5000, help="Maximum detail text characters to print")
    detail.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    detail.set_defaults(func=command_detail, human=print_human_detail)

    args = parser.parse_args(argv)
    try:
        data = args.func(args)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            args.human(data)
        return 0
    except SourceSchemaError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": "source_schema_error", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 6
    except UpstreamError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": "upstream_unavailable", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": "invalid_input", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
