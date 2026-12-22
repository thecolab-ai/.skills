"""Cached, identified fetching and the shared CLI error path (stdlib only)."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli_args  # noqa: E402,F401
import nzfetch  # noqa: E402

# A public project link, never a person's contact details.
USER_AGENT = "thecolab-skills/1.0 (+https://github.com/thecolab-ai/.skills)"
CACHE = Path(__file__).resolve().parents[1] / ".cache"
CACHE_FILES = 12


class SkillError(Exception):
    """A failure with a stable exit code from docs/contracts.md."""

    def __init__(self, code: int, message: str, *, url: str | None = None, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.url = url
        self.retry_after = nzfetch.wait_with(code, retry_after)


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SkillError(2, message)


def _cached(path: Path, url: str, max_age: int) -> tuple[bytes, str] | None:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        stamp = datetime.fromisoformat(saved["retrieved_at"].replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - stamp).total_seconds()
        if saved["source_url"] == url and 0 <= age <= max_age:
            return base64.b64decode(saved["body"], validate=True), saved["retrieved_at"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _saved_at(url: str) -> Path:
    return CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".json")


def unusable(exc: SkillError, *urls: str) -> SkillError:
    """Complete a failure to use these replies. Broken, empty or out of date, they are not kept, so the next run asks again."""
    exc.url = exc.url or urls[0]
    for url in urls:
        try:
            _saved_at(url).unlink(missing_ok=True)
        except OSError:
            pass
    return exc


def _save(path: Path, url: str, body: bytes, stamp: str) -> None:
    try:
        CACHE.mkdir(exist_ok=True)
        with NamedTemporaryFile(mode="w", dir=CACHE, suffix=".part", delete=False) as handle:
            json.dump({"source_url": url, "retrieved_at": stamp, "body": base64.b64encode(body).decode("ascii")}, handle)
        Path(handle.name).replace(path)
        files = sorted(CACHE.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True)
        for old in files[CACHE_FILES:]:
            old.unlink(missing_ok=True)
    except OSError:
        pass  # a read-only install still works, just without the cache


def fetch(url: str, host: str, *, max_age: int, timeout: int) -> tuple[bytes, str]:
    """Return the body and its original retrieval time. Never falls back to stale data."""
    path = _saved_at(url)
    hit = _cached(path, url, max_age) if max_age else None
    if hit:
        nzfetch.forget_wait()  # any wait on record is about another request
        return hit
    try:
        body, _, _ = nzfetch.fetch_bytes(
            url,
            timeout=timeout,
            allowed_hosts={host},
            browser_headers=False,
            headers={"User-Agent": USER_AGENT},
            expect_json=False,
        )
    except nzfetch.RateLimited as exc:
        raise SkillError(4, f"network error: rate limited: {exc}", url=url, retry_after=exc.retry_after) from exc
    except nzfetch.Blocked as exc:
        raise SkillError(4, f"network error: {exc}", url=url, retry_after=exc.retry_after) from exc
    except nzfetch.FetchError as exc:
        raise SkillError(5, f"network error: {exc}", url=url, retry_after=exc.retry_after) from exc
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    _save(path, url, body, stamp)
    return body, stamp
