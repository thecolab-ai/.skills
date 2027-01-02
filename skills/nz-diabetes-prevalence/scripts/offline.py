"""Run this skill's CLI against saved replies instead of the network."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"


def saved(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def ask(replies: dict, *words, code: int = 0, now=None, text: bool = False):
    """Answer each address from `replies` (bytes or an exception); any other address is a failure of the test."""
    asked = []

    def reply(url, **options):
        asked.append(url)
        assert options["allowed_hosts"] and options["timeout"], url
        found = replies[url]
        if isinstance(found, Exception):
            raise found
        return found, "", url

    out, err = io.StringIO(), io.StringIO()
    clock = now or cli.r.datetime(2026, 12, 30, 12, tzinfo=cli.r.nztime.NZ)
    with patch.object(cli.r.nzfetch, "fetch_bytes", side_effect=reply), patch.object(cli.r.nztime, "now", return_value=clock), \
            redirect_stdout(out), redirect_stderr(err):
        actual = cli.main([*words] if text else [*words, "--json"])
    assert actual == code, (words, actual, out.getvalue()[-1500:], err.getvalue())
    if text:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert "status" not in data and data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["results"] == [] and data["error"]["code"] == code and data["error"]["message"]
    else:
        assert "error" not in data and data["meta"]["total"] == len(data["results"])
        assert data["meta"]["partial"] == bool(data["meta"]["skipped_records"])
    data["asked"] = asked
    return data


def check_failures(replies: dict, first: str, *words):
    """A block, an outage, a missing page and a damaged page must each be named as what they are."""
    net = cli.r.nzfetch
    ask({**replies, first: net.Blocked("challenge")}, *words, code=4)
    limited = ask({**replies, first: net.RateLimited("429", retry_after="15")}, *words, code=4)
    assert limited["error"]["retry_after"] == "15"
    ask({**replies, first: net.FetchError("timed out")}, *words, code=5)
    ask({**replies, first: net.UnexpectedReply("HTTP 404")}, *words, code=6)
    ask({**replies, first: net.WrongPage("redirected")}, *words, code=6)
    ask({**replies, first: b"<html><body>Down for maintenance</body></html>"}, *words, code=6)
    ask({**replies, first: b"<html><p>cut"}, *words, code=6)


def live(label: str, *words):
    """One live command for the smoke test: its results, or None when the source is blocked or down."""
    out = cli.run([*words, "--json"])
    error = out.get("error")
    if error and error["code"] in (4, 5):
        print(f"[SKIP] live {label}: {error['message']}")
        return None
    if error:
        print(f"[FAIL] live {label}: {error['message']}")
        raise SystemExit(1)
    print(f"[PASS] live {label}: {len(out['results'])} records, data to {out['meta'].get('latest_data')}")
    return out
