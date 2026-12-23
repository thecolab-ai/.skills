#!/usr/bin/env python3
"""Exercise the job search against synthetic listing cards."""
import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
CARD = FIXTURE["card"]


def page(summary, cards=CARD):
    count = f'<div class="table-counts"><p>{summary}</p></div>'
    return f'<html><input name="query" value="example">{count}{cards}{count}</html>'


def check_pages():
    single = page("Displaying <b>1</b> entry")
    now = datetime(2026, 12, 23, tzinfo=timezone.utc)

    def call(*args, body=single, fault=None):
        with patch.object(cli.nzfetch, "fetch_text", return_value=body, side_effect=fault):
            return cli.run([*args, "--json"])

    row = cli.parse(single, FIXTURE["query"], 1, now)[0][0]
    assert row["title"] == "Parks & Trails" and row["location"] == "Example Town"
    assert row["employment_types"] == ["Casual", "Part Time"]
    assert row["listed_closing_awst"] == "2027-01-07T16:00:00+08:00" and not row["listed_time_passed"]
    assert cli.parse(single.replace("2027", "2020"), "example", 1, now)[0][0]["listed_time_passed"]
    cards = "".join(CARD.replace("example-1", f"example-{i}") for i in range(20))
    first = call("example", body=page("Displaying 1&nbsp;-&nbsp;20 of 21 in total", cards))
    assert first["meta"]["next_page"] == 2 and first["meta"]["returned"] == 20
    last = call("example", "--page", "2", body=page("Displaying 21 - 21 of 21 in total"))
    assert last["meta"]["paging_finished"] and last["meta"]["next_page"] is None
    pair = page("Displaying all 2 entries", CARD + CARD.replace("example-1", "example-2"))
    assert len(call("example", body=pair)["results"]) == 2
    for bad in ("", single[:-9], single.replace("Location Description", "Region"),
                single.replace("AWST", "UTC"), single.replace("entry", "entries", 1),
                single.replace("example", "other"), page("Displaying 1 - 20 of 21 in total"),
                pair.replace("example-2", "example-1")):
        assert call("example", body=bad)["error"]["code"] == 6
    assert call("example", "--page", "2")["error"]["code"] == 6
    assert call("example", body=page("No results found", ""))["error"]["code"] == 2
    for args in (("",), ("x" * 101,), ("example", "--region", "unknown"), ("x", "--page", "0")):
        assert call(*args)["error"]["code"] == 2
    assert call("example", fault=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    assert call("example", fault=cli.nzfetch.Blocked("blocked"))["error"]["code"] == 4
    limited = call("example", fault=cli.nzfetch.RateLimited("HTTP 429", retry_after="20"))
    assert limited["error"]["retry_after"] == "20" and limited["results"] == []


if __name__ == "__main__":
    from contract_test import run_contract_test
    check_pages()
    raise SystemExit(run_contract_test(ROOT))
