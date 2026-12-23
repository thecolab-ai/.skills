#!/usr/bin/env python3
"""Offline index format and error handling."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, TODAY, check_fixture
from contract_test import audit_skill


class Clock(cli.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.combine(TODAY, cls.min.time(), tzinfo=tz)


def invoke(*args, expected=0, page=SAMPLE, failure=None):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    meta = invoke("--limit", "1")["meta"]
    assert meta["partial"] and meta["warning"] and meta["truncated"] and meta["paging_complete"]
    assert invoke("--park", "daintree")["results"][0]["url"].endswith("/27326")
    region = invoke("--region", "Brisbane", page=SAMPLE.replace("3 current", "2 current"))
    assert not region["meta"]["partial"] and len(region["results"]) == 1
    for args in [("--region", "Unknown"), ("--park", " "), ("--park", "Unknown"), ("--limit", "0")]:
        invoke(*args, expected=2)
    for old, new in [('</html>', ''), ('<html>', '<a rel="next">'), ('23 Dec 2026', '1 Dec 2026'),
                     ('Affected parks:', 'Places:'), ('448926', '449931'), ('1 alerts', '2 alerts')]:
        invoke(expected=6, page=SAMPLE.replace(old, new))
    invoke(expected=6, page="")
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
