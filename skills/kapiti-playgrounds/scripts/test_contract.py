#!/usr/bin/env python3
"""Check one directory response offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, failure=None, code=0):
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure), redirect_stdout(output):
        actual = cli.main(["find", "--location", "otaki", *args, "--json"])
    data = json.loads(output.getvalue())
    assert actual == code, data
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    first = run("--limit", "1")
    assert first["meta"]["total_matches"] == 2 and not first["meta"]["paging_complete"]
    second = run("--offset", "1")
    assert second["meta"]["paging_complete"] and second["results"][0]["name"] == "Tōtara Park Playground"
    result = run("--amenity", "swing", "--amenity", "fully fenced", "--name", "totara")
    assert result["results"] == second["results"] and not result["meta"]["update_date_known"]
    for args in [("--offset", "2"), ("--amenity", "pool"), ("--name", "unknown"), ("--location", "Mars"),
                 ("--amenity", "flying fox", "--amenity", "fully fenced")]:
        run(*args, code=2)
    for page in ("", PAGE[:-22], PAGE.replace("data-tags", "data-equipment", 1),
                 PAGE.replace('class="loc"', 'class="unknown"', 1),
                 PAGE.replace('<div class="filter">', '<a rel="next">Next</a>')):
        run(page=page, code=6)
    run(failure=cli.nzfetch.Blocked("blocked"), code=4)
    run(failure=cli.nzfetch.FetchError("unavailable"), code=5)
    limited = run(failure=cli.nzfetch.RateLimited("429", retry_after="120"), code=4)
    assert limited["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
