#!/usr/bin/env python3
"""Offline forest directory and malformed page checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def invoke(*args, expected=0, feed=SAMPLE, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=feed, side_effect=failure):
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
    assert invoke("--place", "forest PARK", "--facility", "toilets", "--facility", "Walking track")["meta"]["returned"] == 1
    assert invoke(feed=SAMPLE.replace("Armidale Forest Park", ""))["results"][0]["includes"] is None
    invoke("--place", "unknown", expected=2)
    invoke("--place", " ", expected=2)
    invoke("--facility", "2WD access", expected=2)
    invoke("--facility", "Unknown", expected=2)
    for old, new in [("g-color-grey", "changed"), ("Walking track", "path"), ("</html>", ""),
                     ("addMarker", "changed"), ("</html>", '<a rel="next"></a></html>')]:
        invoke(feed=SAMPLE.replace(old, new, 1), expected=6)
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
