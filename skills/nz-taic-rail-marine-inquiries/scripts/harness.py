"""Run the CLI in-process against saved replies, or live."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"


def load(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def ask(*argv: str, replies=None, seen: list | None = None) -> tuple[int, dict]:
    """JSON answer. ``replies`` maps part of an address to bytes or an exception. The match nearest the end wins."""
    if replies is None:
        code, out, _ = run(*argv, "--json")
        return code, json.loads(out)

    def fetch(url, **_):
        if seen is not None:
            seen.append(url)
        for part in sorted(replies, key=lambda p: (url.rfind(p) + len(p) if p in url else -1, len(p)), reverse=True):
            if part in url:
                if isinstance(replies[part], Exception):
                    raise replies[part]
                return replies[part], "", url
        raise AssertionError(f"unexpected request: {url}")

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        code, out, _ = run(*argv, "--json")
    return code, json.loads(out)


def check_envelope(code: int, data: dict) -> None:
    assert "status" not in data
    assert data["meta"]["source_url"].startswith("https://") and data["meta"]["retrieved_at"].endswith("Z")
    assert isinstance(data["results"], list)
    assert ("error" in data) == bool(code)
    if code:
        assert data["error"]["code"] == code and not data["results"]


def check_failures(argv: list[str], first: str, others: dict | None = None) -> None:
    """Refusals, outages and damaged pages at the first address stay errors."""
    cases = [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4), (cli.nzfetch.Blocked("challenge"), 4),
             (cli.nzfetch.FetchError("timed out"), 5), (cli.nzfetch.UnexpectedReply("HTTP 404"), 6),
             (b"", 6), (b"<html><body>Down for maintenance</body></html>", 6)]
    for reply, expected in cases:
        code, data = ask(*argv, replies={**(others or {}), first: reply})
        assert code == expected, (reply, code, data)
        check_envelope(code, data)
        assert data["error"].get("retry_after") == getattr(reply, "retry_after", None)


def live(name: str, argv: list[str], check) -> int:
    code, data = ask(*argv)
    if code in (4, 5):
        print(f"[SKIP] live {name}: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live {name}: {data['error']['message']}")
        return code
    check_envelope(code, data)
    check(data)
    print(f"[PASS] live {name}: {len(data['results'])} records")
    return 0
