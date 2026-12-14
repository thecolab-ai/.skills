#!/usr/bin/env python3
"""Search public Bluesky posts and read public account feeds (no login).

Uses the Bluesky AppView's unauthenticated XRPC endpoints. Tuned for NZ
situational awareness: keyword search with recency sort, author feeds for
official accounts, and machine-readable output. Public posts only.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import urllib.parse
from datetime import datetime
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

BASE = "https://api.bsky.app/xrpc/"
ALLOWED_HOSTS = frozenset({"api.bsky.app"})
SOURCE_NAME = "Bluesky public AppView"
HANDLE_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{2,252}$")
DID_RE = re.compile(r"^did:[a-z0-9]+:[A-Za-z0-9._%:-]+$")
# getAuthorFeed's maximum page size. There is no lexicon filter that drops
# reposts, so the feed command reads one full page and then applies --limit
# to posts the account actually authored.
AUTHOR_FEED_PAGE_LIMIT = 100
AUTHOR_FEED_FILTER = "posts_no_replies"
REASON_REPOST = "app.bsky.feed.defs#reasonRepost"


def die(message: str, code: int = 1) -> None:
    print(f"bluesky-nz: {message}", file=sys.stderr)
    raise SystemExit(code)


def get(method: str, params: dict[str, Any]) -> tuple[dict[str, Any], str]:
    url = BASE + method + "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    try:
        data = nzfetch.fetch_json(url, timeout=30, allowed_hosts=ALLOWED_HOSTS)
    except nzfetch.RateLimited as exc:
        die(f"network error: rate_limited: retry_after={exc.retry_after}: {exc}", 4)
    except nzfetch.Blocked as exc:
        die(f"network error: {exc}", 4)
    except nzfetch.FetchError as exc:
        # XRPC signals bad input as HTTP 400 (e.g. unknown actor, empty query);
        # nzfetch surfaces that as FetchError before the JSON body is readable.
        if "HTTP 400" in str(exc) or "HTTP 404" in str(exc):
            die(f"request rejected by Bluesky ({exc}): check the handle or query", 2)
        die(f"upstream unavailable: {exc}", 5)
    return data, url


def post_web_url(uri: str | None, handle: str | None) -> str | None:
    if not uri or not uri.startswith("at://"):
        return None
    parts = uri.split("/")
    if len(parts) < 5 or not parts[-1]:
        return None
    actor = handle or parts[2]
    return f"https://bsky.app/profile/{actor}/post/{parts[-1]}"


def normalise_post(post: dict[str, Any]) -> dict[str, Any]:
    author = post.get("author") if isinstance(post.get("author"), dict) else {}
    record = post.get("record") if isinstance(post.get("record"), dict) else {}
    handle = author.get("handle")
    return {
        "author_handle": handle,
        "author_name": author.get("displayName"),
        "text": record.get("text"),
        "created_at": record.get("createdAt"),
        "langs": record.get("langs") or [],
        "replies": post.get("replyCount"),
        "reposts": post.get("repostCount"),
        "likes": post.get("likeCount"),
        "url": post_web_url(post.get("uri"), handle),
    }


class FeedShapeError(ValueError):
    """Author-feed JSON did not match the AppView response shape."""


def is_repost(item: Any) -> bool:
    """True only for lexicon reasonRepost. reasonPin is the account's own post."""
    if not isinstance(item, dict):
        return False
    reason = item.get("reason")
    if not isinstance(reason, dict):
        return False
    return reason.get("$type") == REASON_REPOST


def author_feed_params(actor: str) -> dict[str, Any]:
    return {"actor": actor, "limit": AUTHOR_FEED_PAGE_LIMIT, "filter": AUTHOR_FEED_FILTER}


def select_authored_feed(items: list[Any], limit: int) -> tuple[list[dict[str, Any]], int, int]:
    """Collect up to `limit` non-repost feed items from one page.

    Returns (authored items, reposts excluded, items scanned). Scanning stops
    once `limit` authored items are collected, so later reposts are not counted.
    Non-object items are scanned and skipped.
    """
    authored: list[dict[str, Any]] = []
    excluded = 0
    scanned = 0
    for item in items:
        scanned += 1
        if not isinstance(item, dict):
            continue
        if is_repost(item):
            excluded += 1
            continue
        authored.append(item)
        if len(authored) >= limit:
            break
    return authored, excluded, scanned


def authored_posts_from_page(data: Any, limit: int) -> tuple[list[dict[str, Any]], int, int]:
    if not isinstance(data, dict) or not isinstance(data.get("feed"), list):
        raise FeedShapeError("author feed response missing a feed array")
    return select_authored_feed(data["feed"], limit)


def clean_handle(raw: str) -> str:
    actor = raw.strip().lstrip("@")
    if actor.startswith("did:"):
        if not DID_RE.match(actor):
            die(f"invalid DID {raw!r}: expected e.g. did:plc:abc123...", 2)
        return actor
    actor = actor.lower()
    if not HANDLE_RE.match(actor) or "." not in actor:
        die(f"invalid handle {raw!r}: expected e.g. some-account.bsky.social or a did:plc: identifier", 2)
    return actor


def emit(payload: dict[str, Any], as_json: bool, lines: list[str]) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False))
    else:
        for line in lines:
            print(line)


def render_posts(posts: list[dict[str, Any]]) -> list[str]:
    lines = []
    for p in posts:
        text = " ".join((p.get("text") or "").split())
        if len(text) > 160:
            text = text[:157] + "..."
        lines.append(f"- {p['created_at']} @{p['author_handle']}: {text}")
        if p.get("url"):
            lines.append(f"    {p['url']} (♥{p.get('likes')} ↻{p.get('reposts')})")
    return lines


def cmd_search(args: argparse.Namespace) -> None:
    if not args.query.strip():
        die("search query must not be empty", 2)
    if args.since:
        try:
            datetime.fromisoformat(args.since.replace("Z", "+00:00"))
        except ValueError:
            die(f"invalid --since {args.since!r}: expected ISO 8601, e.g. 2026-07-21 or 2026-07-21T00:00:00Z", 2)
    data, url = get(
        "app.bsky.feed.searchPosts",
        {"q": args.query, "limit": args.limit, "sort": args.sort, "since": args.since, "lang": args.lang},
    )
    if not isinstance(data, dict) or not isinstance(data.get("posts"), list):
        die("schema error: search response missing a posts array", 6)
    if not all(isinstance(p, dict) for p in data["posts"]):
        die("schema error: search posts entry is not an object", 6)
    posts = [normalise_post(p) for p in data["posts"]]
    payload = {
        "kind": "search",
        "source": SOURCE_NAME,
        "source_url": url,
        "query": args.query,
        "sort": args.sort,
        "count": len(posts),
        "note": "public posts only; crowd content is unverified — corroborate before acting",
        "posts": posts,
    }
    emit(payload, args.json, [f"Bluesky posts matching {args.query!r} ({args.sort}): {len(posts)}"] + render_posts(posts))


def cmd_feed(args: argparse.Namespace) -> None:
    handle = clean_handle(args.handle)
    # posts_no_replies drops replies only. Reposts stay on the page as
    # reasonRepost, so a small API limit can be entirely reposts even when the
    # account has its own posts further down the same page.
    data, url = get("app.bsky.feed.getAuthorFeed", author_feed_params(handle))
    try:
        authored, excluded, scanned = authored_posts_from_page(data, args.limit)
    except FeedShapeError as exc:
        die(f"upstream unavailable: {exc}", 5)
    posts = [normalise_post(item.get("post") or {}) for item in authored]
    payload = {
        "kind": "feed",
        "source": SOURCE_NAME,
        "source_url": url,
        "handle": handle,
        "count": len(posts),
        "reposts_excluded": excluded,
        "feed_items_scanned": scanned,
        "posts": posts,
    }
    emit(
        payload,
        args.json,
        [f"@{handle}: {len(posts)} recent posts ({payload['reposts_excluded']} reposts of other accounts excluded)"]
        + render_posts(posts),
    )


def cmd_profile(args: argparse.Namespace) -> None:
    handle = clean_handle(args.handle)
    data, url = get("app.bsky.actor.getProfile", {"actor": handle})
    if not isinstance(data, dict) or not isinstance(data.get("handle"), str) or not data["handle"].strip():
        die("schema error: profile response missing a handle", 6)
    profile_handle = data["handle"].strip()
    payload = {
        "kind": "profile",
        "source": SOURCE_NAME,
        "source_url": url,
        "handle": profile_handle,
        "display_name": data.get("displayName"),
        "description": data.get("description"),
        "followers": data.get("followersCount"),
        "posts": data.get("postsCount"),
        "created_at": data.get("createdAt"),
        "url": f"https://bsky.app/profile/{profile_handle}",
    }
    emit(
        payload,
        args.json,
        [
            f"@{payload['handle']} — {payload['display_name']} ({payload['followers']} followers, {payload['posts']} posts)",
            " ".join((payload["description"] or "").split()),
            str(payload["url"]),
        ],
    )


def positive_int(maximum: int):
    def parse(raw: str) -> int:
        try:
            value = int(raw)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{raw!r} is not an integer")
        if not 1 <= value <= maximum:
            raise argparse.ArgumentTypeError(f"must be between 1 and {maximum}")
        return value

    return parse


def main() -> None:
    parser = argparse.ArgumentParser(description="Search public Bluesky posts and account feeds (read-only)")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="search public posts by keyword or phrase")
    s.add_argument("query", help='search terms, e.g. "wellington flooding" or "state of emergency"')
    s.add_argument("--sort", choices=("latest", "top"), default="latest", help="recency or engagement (default latest)")
    s.add_argument("--since", help="only posts after this ISO 8601 time")
    s.add_argument("--lang", help="BCP-47 language filter, e.g. en")
    s.add_argument("--limit", type=positive_int(100), default=25, help="maximum posts (default 25)")
    s.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("feed", help="recent public posts from one account")
    s.add_argument("handle", help="account handle, e.g. metservice.com")
    s.add_argument("--limit", type=positive_int(100), default=20, help="maximum posts (default 20)")
    s.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    s.set_defaults(func=cmd_feed)

    s = sub.add_parser("profile", help="public profile summary for one account")
    s.add_argument("handle", help="account handle")
    s.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    s.set_defaults(func=cmd_profile)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
