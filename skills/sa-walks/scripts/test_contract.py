#!/usr/bin/env python3
"""Offline Walking SA and malformed page checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli, "MINIMUM", 2), patch.object(cli.nzfetch, "fetch_text", return_value=feed, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    data = invoke("--place", "HEYSEN")
    assert data["meta"]["partial_coverage"] and data["meta"]["returned"] == 1
    assert "latest_data" not in data["meta"]
    assert invoke("--tag", "dog-friendly", "--tag", "wheelchair-accessible")["results"][0]["distance_km"] == 1
    assert invoke(feed=SAMPLE.replace('walklength="12"', 'walklength=""'))["results"][0]["distance_km"] is None
    invoke("--place", " ", expected=2)
    invoke("--place", "missing", expected=2)
    invoke("--tag", "dogs", expected=2)
    invoke("--tag", "full-day", "--tag", "dog-friendly", expected=2)
    for old, new in [("94327", "1277"), ("walklength=", "changed="), ("</html>", ""),
                     ("(3)", "(1)"), ("</html>", '<a rel="next"></a></html>')]:
        invoke(feed=SAMPLE.replace(old, new), expected=6)
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    main()
