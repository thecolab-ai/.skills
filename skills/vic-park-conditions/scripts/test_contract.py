#!/usr/bin/env python3
"""Offline listing and filter checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import run_contract_test


def run(page, code, *args):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()[:100]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.URL
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    page = SAMPLE.replace("Great Circle Drive is closed.", '<h4>Great Circle Drive is closed.</h4>'
                          '<a href="/map.pdf">Map</a>')
    hit = run(page, 0, "--park", "yangs", "--keyword", "branding")
    assert hit["results"][0]["links"] == ["https://www.parks.vic.gov.au/map.pdf"]
    assert hit["meta"]["matched"] == 1 and hit["meta"]["source_date"] is None
    limited = run(SAMPLE, 0, "--park", "You Yangs", "--limit", "1")
    assert limited["meta"]["truncated"] and limited["meta"]["matched"] == 2
    assert len(limited["results"]) == 1 and limited["meta"]["paging_complete"]
    for args in (["--park", "nowhere"], ["--keyword", " "], ["--limit", "0"]):
        run(SAMPLE, 2, *args)
    for broken in ("", SAMPLE[:-15], SAMPLE.replace("item--coc", "changed"),
                   SAMPLE.replace("<h4>", "<h5>"), SAMPLE.replace("change-of-conditions__title-text", "changed", 1),
                   SAMPLE.replace("change-of-conditions__content", "changed", 1),
                   SAMPLE.replace("</body>", '<a rel="next">Next</a></body>'),
                   SAMPLE.replace("</li>\n</ul></body>", "</ul></body>"), SAMPLE.replace('</li>', '', 1), SAMPLE + SAMPLE):
        run(broken, 6)
    run(cli.nzfetch.Blocked("challenge"), 4)
    run(cli.nzfetch.FetchError("timeout"), 5)
    limited = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)
    assert limited["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check_fixture()
    check()
    print("[PASS] notice bodies, links, incomplete listings, filters and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
