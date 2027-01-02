#!/usr/bin/env python3
"""Answer the CLI's requests from fixtures, so the contract test never goes online."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import cli
import customs

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def read(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def ask(*args: str, site: dict, code: int = 0) -> dict:
    """Run one command as JSON and as text. ``site`` maps each address to its bytes or its failure."""
    def reply(url, **_options):
        assert url in site, f"unexpected request: {url}"
        if isinstance(site[url], Exception):
            raise site[url]
        return site[url], "", url

    found = []
    for extra in (["--json"], []):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(customs.nzfetch, "fetch_bytes", reply), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            exit_code = cli.main([*args, *extra])
        assert exit_code == code, (args, exit_code, out.getvalue()[:600], err.getvalue()[:600])
        found.append((out.getvalue(), err.getvalue()))
    payload = json.loads(found[0][0])
    meta = payload["meta"]
    assert "status" not in payload and isinstance(payload["results"], list)
    assert meta["source_url"].startswith(customs.SITE) and meta["publisher"] and meta["retrieved_at"].endswith("Z")
    if code:
        assert payload["results"] == [] and payload["error"]["code"] == code
        assert payload["error"]["message"] in found[1][1] and not found[1][0]
    else:
        assert "error" not in payload and meta["returned"] == len(payload["results"])
        assert meta["source_url"] in found[1][0] and "Retrieved" in found[1][0]
        assert len(payload["results"]) or "No matching records" in found[1][0]
    return payload


def check_failures(*args: str, site: dict, url: str) -> int:
    """Losing ``url`` must never look like an answer."""
    fetch = customs.nzfetch
    limited = fetch.RateLimited("HTTP 429", retry_after="120")
    assert ask(*args, site={**site, url: limited}, code=4)["error"]["retry_after"] == "120"
    ask(*args, site={**site, url: fetch.Blocked("challenge page")}, code=4)
    assert ask(*args, site={**site, url: fetch.FetchError("timed out")}, code=5)["meta"]["source_url"] == url
    ask(*args, site={**site, url: fetch.WrongPage("redirected elsewhere")}, code=6)
    whole = site[url]
    for damaged in (b"", b"<html><body>Service unavailable</body></html>", whole[:len(whole) // 2]):
        ask(*args, site={**site, url: damaged}, code=6)
    return 7


def live(*args: str) -> dict | None:
    """One real command. None, with the reason printed, when Customs cannot be reached from here."""
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("cli.py")), *args, "--json"],
                          capture_output=True, text=True, timeout=150)
    payload = json.loads(done.stdout)
    if done.returncode in (4, 5):
        print(f"[SKIP] live {' '.join(args)}: {payload['error']['message']}")
        return None
    assert done.returncode == 0, payload.get("error")
    return payload
