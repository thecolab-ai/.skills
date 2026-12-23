#!/usr/bin/env python3
"""Offline seasonal board filters and failure cases."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, check_fixture
from contract_test import audit_skill


class Clock(cli.datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW


def invoke(*args, expected=0, page=SAMPLE, failure=None):
    with patch.object(cli, "datetime", Clock), patch.object(
            cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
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
    match = invoke("--section", "summer lifts", "--name", "cruiser")
    assert match["meta"]["listed"] == 2 and match["meta"]["returned"] == 1
    assert match["results"][0]["name"] == "Cruiser Chairlift (MTB)"
    for args in [("--section", "Unknown"), ("--name", " "), ("--name", "Unknown")]:
        invoke(*args, expected=2)
    for old, new in [('</html>', ''), ('<html>', '<a rel="next">'), ('2026', '2025'), ('2026', '2027'),
                     ('class="name"', 'class="renamed"'), ('alt="Closed"', ''), ('update-info', 'new')]:
        invoke(expected=6, page=SAMPLE.replace(old, new))
    for old, new in [('class="status-label" title="closed"', 'class="status-label closed" title="closed"'),
                     ('alt="Closed"', 'alt=" "'), ('alt="Closed"', 'alt="&nbsp;"')]:
        invoke(expected=6, page=SAMPLE.replace(old, new))
    invoke(expected=6, page="")
    invoke(expected=4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(expected=5, failure=cli.nzfetch.FetchError("unavailable"))
    limit = invoke(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="40"))
    assert limit["error"]["retry_after"] == "40"
    print(json.dumps(audit))


if __name__ == "__main__":
    main()
