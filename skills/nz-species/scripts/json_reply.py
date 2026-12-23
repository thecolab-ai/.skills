"""Read a JSON source without calling every unreadable reply an access block.

nzfetch.fetch_json reports any web page, even an empty one, as a block. That hides a
maintenance page or a changed address. Here a reply that arrived but cannot be read is
UnreadableReply (exit 6), unless its own words show that it is a block or a bot check.
HTTP 403/406/429/451 and nzfetch's own challenge markers still raise nzfetch.Blocked.
Every skill that needs this file carries the same copy; tests/test_json_replies.py checks that.
"""
from __future__ import annotations

import html
import json
import re
from typing import Any, Callable

import nzfetch

# Matched against the words a reader would see, so a script name or a reCAPTCHA footer is not enough.
WALL_WORDS = re.compile(
    r"\baccess (?:is |was |has been )?(?:denied|forbidden|blocked)\b(?! for user)"  # "for user": a database fault
    r"|\baccess to th(?:is|e) (?:page|site|website|resource|service) (?:has been|is|was) (?:denied|blocked|forbidden)\b"
    r"|\byou (?:do not|don't) have permission to (?:access|view)\b"
    r"|\byou (?:have been|are|were) (?:\w+ )?blocked\b"
    r"|\b(?:request|url)\b[^.]{0,30}\b(?:blocked|rejected|denied)\b"
    r"|\b(?:complete|solve|enter|pass|type)\b[^.]{0,40}captcha\b"
    r"|\bare you (?:a )?(?:human|robot|bot)\b|\bnot a (?:ro)?bot\b|\byou(?:'re| are) (?:a )?human\b"
    r"|\b(?:unusual|suspicious|automated) (?:traffic|activity|requests|access|queries)\b"
    r"|\bsecurity (?:checkpoint|verification)\b|\bclient challenge\b|\bpardon our interruption\b"
    r"|\b403 forbidden\b|\btoo many requests\b|\brate limit(?:ed| exceeded)\b"
)
HIDDEN = re.compile(r"<!--.*?-->|<(script|style)\b.*?</\1\s*>", re.S | re.I)


class UnreadableReply(nzfetch.FetchError):
    """The source answered successfully, but the reply is empty or is not the data."""


def is_wall(reply: str) -> bool:
    """True when a reply that is not JSON says it is a block or a bot check."""
    if "captcha-delivery.com" in reply or "px-captcha" in reply:  # DataDome and PerimeterX pages may show no words
        return True
    seen = html.unescape(re.sub(r"<[^>]*>", " ", HIDDEN.sub(" ", reply[:200_000])))
    return bool(WALL_WORDS.search(" ".join(seen.replace("’", "'").lower().split())))


def fetch_json(url: str, *, loads: Callable[[str], Any] = json.loads, **options: Any) -> Any:
    """nzfetch.fetch_json, but an empty or unreadable success raises UnreadableReply."""
    options.setdefault("accept", "application/json,*/*")

    def blocked(text: str) -> bool:  # checked inside nzfetch, so a block page gets the usual proxy retries
        try:
            loads(text.removeprefix("\ufeff"))
        except ValueError:
            return is_wall(text)
        return False

    try:
        body = nzfetch.fetch_bytes(url, expect_json=False, is_challenge=blocked, **options)[0]
    except nzfetch.InvalidCompressedBody as exc:  # includes an empty body labelled gzip
        raise UnreadableReply(f"invalid JSON from {url}: {exc}") from exc
    text = body.decode("utf-8-sig", "replace")
    try:
        return loads(text)
    except ValueError as exc:
        what = "the reply is empty" if not text.strip() else "the reply is a web page, not data" if text.lstrip().startswith("<") else exc
        raise UnreadableReply(f"invalid JSON from {url}: {what}") from exc
