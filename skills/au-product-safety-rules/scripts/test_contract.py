#!/usr/bin/env python3
"""Exercise ACCC listing integrity and error envelopes offline."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, check, fixture
from contract_test import run_contract_test


def tests():
    check()
    assert fixture("--find", "súnglasses")["results"]
    row, = fixture("--find", "“Māgnets–toy”")["results"]
    assert row["title"] == "Toys containing magnets mandatory standard"
    batteries = PAGE.replace("Toys containing magnets", "Button and coin batteries")
    for query in ("button batteries", "button battery"):
        assert fixture("--find", query, page=batteries)["meta"]["returned"] == 1
    bottles = PAGE.replace("Toys containing magnets", "Baby bottle self-feeding devices")
    assert fixture("--find", "bāby bottles", page=bottles)["meta"]["returned"] == 1
    assert fixture("--find", "batteries button", page=batteries.replace("batteries", "battery"))["results"]
    for query in ("toy net", "toy sunglasses", "toy choking"):
        assert fixture("--find", query)["error"]["code"] == 2
    first = PAGE[PAGE.index('<div  class="card-wrapper'):PAGE.rindex('<div  class="card-wrapper')]
    duplicate = PAGE.replace("1 - 2 of 2 items shown", "1 - 3 of 3 items shown" + first)
    partial = fixture(page=duplicate)
    assert partial["meta"]["skipped_count"] == 2 and "Sunglasses" in partial["meta"]["skipped"][0]
    assert partial["results"] == [row]
    assert fixture("--find", "sunglasses", page=duplicate)["error"]["code"] == 6
    for marker in ('<input name="hazard" checked>', 'Service unavailable'):
        assert fixture(page=PAGE.replace("<form>", "<form>" + marker))["error"]["code"] == 6
    try:
        cli.parse(json.dumps([{"command": "insert", "data": PAGE}]),
                  "standard", cli.LISTS["standards"][2], query="missing")
    except ValueError:
        pass
    else:
        raise AssertionError("Missing filter echo accepted")
    for arg in (" ", "never-matches"):
        assert fixture("--find", arg)["error"]["code"] == 2
    assert cli.lookup(["recalls"])["error"]["code"] == 2
    for extra in ('<input value="other" name="query">', "<a rel='next' href='?page=2'>Next</a>",
                  "<a rel='nofollow next' href='?page=2'>Next</a>"):
        assert fixture(page=PAGE.replace("<form>", "<form>" + extra)).get("error", {}).get("code") == 6
    for page in ("", PAGE[:-8], PAGE.replace("of 2", "of 3"), PAGE.replace("1 -", "11 -"),
                 PAGE.replace("psa-standard", "psa-ban"), PAGE.replace("data_url", "missing"),
                 PAGE.replace("card-wrapper", "unreadable", 1), PAGE + '<a rel="next">'):
        assert fixture(page=page)["error"]["code"] == 6
    broken = PAGE.replace("name-field-psa-summary", "changed", 1)
    data = fixture(page=broken)
    assert data["meta"]["partial"] and "Sunglasses" in data["meta"]["skipped"][0]
    assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 1
    assert fixture("--find", "sunglasses", page=broken)["error"]["code"] == 6
    for exc, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            reply = cli.lookup(["bans"])
        assert reply["error"]["code"] == code and not reply["results"]
        if exc.retry_after:
            assert reply["error"]["retry_after"] == "20"


def check_empty():
    data = (Path(__file__).resolve().parents[1] / "tests/fixtures/no-results.json").read_bytes()
    kind, _, path = cli.LISTS["bans"]
    assert cli.parse(data, kind, path, query="zzqxzzqx") == ([], [])
    for bad in (data.replace(b"view-empty", b"unavailable"), data.replace(b"results.", b"more."),
                data.replace(b"</h4>", b"</h4><a rel='next'>"), data.replace(b"zzqxzzqx", b"other")):
        try:
            cli.parse(bad, kind, path, query="zzqxzzqx")
        except ValueError:
            continue
        raise AssertionError("Unconfirmed ACCC result accepted")
    # The actual CLI asks for an unfiltered view. Reject the filtered response and lost view arguments.
    def fetch(url, **kwargs):
        return data, "application/json", url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        assert cli.lookup(["bans"])["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(data, "", cli.ROOT + "/views/ajax")):
        result = cli.lookup(["bans"])
        assert result["error"]["code"] == 6 and "redirect" in result["error"]["message"]
    empty = PAGE.split("1 - 2")[0] + "0 items shown</form></div>"
    assert fixture(page=empty)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    tests()
    print("[PASS] totals, filters, partial cards and outages")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
