#!/usr/bin/env python3
"""Paced, cached reads of Stats NZ hosts.

www.stats.govt.nz/robots.txt asks for ``Crawl-delay: 10``. Every Stats NZ request
waits until 10 seconds after the previous one to the same host. The last request
time is kept on disk, so separate CLI runs share the pace.
The same file ships in stats-nz and nz-overseas-trade; keep both copies identical.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import pathlib
import sys
import tempfile
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "lib"))
import nzfetch  # noqa: E402

try:
    import fcntl
except ImportError:  # Windows: pace within one process only
    fcntl = None  # type: ignore[assignment]

CRAWL_DELAY = 10.0
CATALOGUE_TTL = 3600
FILE_TTL = 24 * 3600
KEEP_FOR = 3 * 24 * 3600
_last_request: dict[str, float] = {}


class SourceError(Exception):
    """A failure with a docs/contracts.md exit code and the URL it came from."""

    def __init__(self, code: int, message: str, source_url: str, retry_after: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.source_url = source_url
        self.retry_after = retry_after


@dataclass
class Fetched:
    body: bytes
    content_type: str
    final_url: str
    retrieved_at: str
    from_cache: bool = False


def cache_dir() -> pathlib.Path | None:
    """Return the private shared cache folder, or None when it cannot be written."""
    root = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    folder = pathlib.Path(root) / "thecolab-stats-nz"
    try:
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        return folder if os.access(folder, os.W_OK) else None
    except OSError:
        return None


@contextlib.contextmanager
def paced(url: str) -> Iterator[None]:
    """Hold this host's turn: wait out the crawl delay, then stamp the finish time."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    folder = cache_dir()
    handle = None
    try:
        if folder is not None and fcntl is not None:
            handle = open(folder / f"last-request-{host}", "a+", encoding="ascii")
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.seek(0)
            with contextlib.suppress(ValueError):
                _last_request[host] = max(_last_request.get(host, 0.0), float(handle.read() or 0))
        now = time.time()
        # A stamp from the future (clock change) must not cause an endless wait.
        wait = min(CRAWL_DELAY, _last_request.get(host, 0.0) + CRAWL_DELAY - now)
        if wait > 0:
            time.sleep(wait)
        try:
            yield
        finally:
            _last_request[host] = time.time()
            if handle is not None:
                handle.seek(0)
                handle.truncate()
                handle.write(f"{_last_request[host]:.3f}")
                handle.flush()
    finally:
        if handle is not None:
            handle.close()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _read_cache(url: str, ttl: float) -> Fetched | None:
    folder = cache_dir()
    if folder is None or ttl <= 0:
        return None
    key = hashlib.sha256(url.encode()).hexdigest()
    try:
        meta = json.loads((folder / f"{key}.json").read_text(encoding="utf-8"))
        age = time.time() - float(meta["saved"])
        if meta["url"] != url or not 0 <= age < ttl:
            return None
        body = (folder / f"{key}.body").read_bytes()
        if hashlib.sha256(body).hexdigest() != meta["sha256"]:
            return None
        return Fetched(body, meta["content_type"], meta["final_url"], meta["retrieved_at"], True)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _write_cache(url: str, item: Fetched) -> None:
    folder = cache_dir()
    if folder is None:
        return
    key = hashlib.sha256(url.encode()).hexdigest()
    meta = {
        "url": url,
        "saved": time.time(),
        "sha256": hashlib.sha256(item.body).hexdigest(),
        "content_type": item.content_type,
        "final_url": item.final_url,
        "retrieved_at": item.retrieved_at,
    }
    with contextlib.suppress(OSError):
        for old in folder.iterdir():
            if old.suffix in {".body", ".json", ".tmp"} and time.time() - old.stat().st_mtime > KEEP_FOR:
                old.unlink(missing_ok=True)
        for suffix, data in ((".body", item.body), (".json", json.dumps(meta).encode())):
            fd, temp = tempfile.mkstemp(dir=folder, suffix=".tmp")
            with os.fdopen(fd, "wb") as out:
                out.write(data)
            os.replace(temp, folder / f"{key}{suffix}")


def fetch(url: str, *, ttl: float = 0, timeout: int = 90, **options) -> Fetched:
    """Read one URL through nzfetch at the polite pace, or from a cache under *ttl* seconds old.

    Raises SourceError with the repository exit code for every failure.
    """
    cached = _read_cache(url, ttl)
    if cached is not None:
        return cached
    try:
        with paced(url):
            body, content_type, final_url = nzfetch.fetch_bytes(url, timeout=timeout, **options)
    except nzfetch.RateLimited as exc:
        raise SourceError(4, f"network error: rate limited: {exc}", url, exc.retry_after) from exc
    except nzfetch.ResponseTooLarge as exc:
        raise SourceError(7, f"download is larger than this skill reads: {exc}", url) from exc
    except nzfetch.Blocked as exc:
        raise SourceError(4, f"network error: {exc}", url) from exc
    except nzfetch.FetchError as exc:
        raise SourceError(5, f"network error: {exc}", url) from exc
    item = Fetched(body, content_type, final_url, _utc_now())
    if ttl > 0:
        _write_cache(url, item)
    return item
