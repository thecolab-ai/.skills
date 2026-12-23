#!/usr/bin/env python3
"""Verify calendar and timing fixtures, then check one visible event."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    card, detail = sample["index"], sample["detail"]
    index = (card * 2 + card.replace("/demo", "/demo-2") + "</html>").encode()
    full = ((detail + "</html>").encode(), "text/html", cli.BASE + "/event/demo")
    query = ["--event", "demo"]
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        clock.now.return_value = datetime(2027, 1, 10, tzinfo=cli.NZ)
        fetch.return_value = (index, "text/html", cli.INDEX)
        assert run("--event", "../bad")[0] == run("--search", " ")[0] == 2
        fetch.assert_not_called()
        assert run("--search", "unknown")[0] == run("--event", "unknown")[0] == 2
        code, result = run("--search", "CUP")
        assert code == 0 and result["meta"]["listed"] == 2
        assert [x["id"] for x in result["results"]] == ["demo", "demo-2"]
        for bad in (b"", index[:-8], index.replace(b"event-title", b"heading", 1),
                    index.replace(b"Sample", b"Other", 1), b'<a rel="next">' + index):
            fetch.return_value = (bad, "text/html", cli.INDEX)
            assert run()[0] == 6
        first = (index, "text/html", cli.INDEX)
        fetch.side_effect = [first, full]
        row = run(*query)[1]["results"][0]
        assert row["key_timings"] == ["Saturday", "2pm: Open", "Sunday", "3pm: Final"]
        assert row["start_date"] == "2027-01-09" and row["end_date"] == "2027-01-10"
        fetch.side_effect = [first, (full[0].replace(b"Key timings", b"Other"), *full[1:])]
        assert run(*query)[1]["results"][0]["key_timings"] is None
        for bad in (full[0].replace(b"Saturday", b"Friday"), full[0].replace(b"Sample", b"Other"),
                    full[0].replace(b"rich-text-block", b"other"), full[0].replace(b">9<", b">8<")):
            fetch.side_effect = [first, (bad, *full[1:])]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime(2027, 1, 11, tzinfo=cli.NZ)
        fetch.side_effect = [first, full]
        assert run(*query)[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture calendar, timing sections, stale and incomplete events, failures")
    code, data = run()
    if not code:
        assert data["meta"]["listed"] == len(data["results"]) > 0
        print("[PASS] live calendar", data["meta"]["listed"])
        code, data = run("--event", data["results"][0]["id"])
    if code:
        print("[SKIP]" if code in (4, 5) else "[FAIL]", data["error"]["message"])
        return 0 if code in (4, 5) else 1
    assert data["results"][0]["full_date"]
    print("[PASS] live dated event", data["results"][0]["start_date"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
