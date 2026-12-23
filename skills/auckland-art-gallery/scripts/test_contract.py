#!/usr/bin/env python3
"""Offline gallery checks, including inconsistent and blocked second pages."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(pages, expected, *args):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=pages) as fetch, patch.object(cli, "PAGE_SIZE", 1):
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.ROOT)
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == len(pages)
        if len(pages) == 2:
            assert fetch.call_args.args[0] == cli.ROOT + "/visit/events?page=2"
        return data


def checks():
    first, exhibitions = fixture()
    second = (first.replace("Page 1", "Page 2").replace("test-tour", "second")
              .replace("Free", "Sold out").replace("Test hīkoi &amp; tour", "Second")
              .replace("6 Feb 2020 - 8 Feb 2020", "9 Feb 2020"))
    pages = [first, second]
    check([], 2, "past")
    check([], 2, "events", " ")
    check(pages, 2, "events", "missing")
    check([exhibitions], 2, "exhibitions", "--free")
    result = check(pages, 0, "events", "workshops")
    assert result["meta"]["total"] == result["meta"]["listed"] == 2
    assert result["meta"]["paging_complete"] and len(result["meta"]["source_pages"]) == 2
    assert result["meta"]["latest_data"] is None and "conflict" in result["meta"]["warnings"][-1]
    row = result["results"][1]
    assert row["admission"] == "Sold out" and row["start"] == row["end"] == "2020-02-09"
    assert row["page"] == 2 and row["url"].endswith("/second")
    assert check(pages, 0, "events", "HIKOI", "--free")["meta"]["total"] == 1
    assert check(pages, 0, "events", "--free")["meta"]["total"] == 1
    assert check([exhibitions], 0, "exhibitions")["results"][0]["admission"] == "Tickets required"
    for bad in (first, "", second[:-15], second.replace("/second", "/test-tour"),
                second.replace("Upcoming", "Past"), second.replace("(2)", "(3)"),
                second.replace("Sold out", ""), second.replace("9 Feb", "31 Feb"),
                second.replace("/second", "/../external"), second.replace("<h5", "<h4")):
        check([first, bad], 6, "events", "--free")
    for bad in (first.replace("(2)", "(0)"), first.replace("6 Feb", "9 Feb"), first + first):
        check([bad], 6, "events")
    check([cli.nzfetch.Blocked("403")], 4, "events")
    check([first, cli.nzfetch.FetchError("timeout")], 5, "events")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([first, limited], 4, "events")["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["dates", "labels", "paging", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
