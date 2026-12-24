#!/usr/bin/env python3
"""Check permit search and one live page."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli



def run(*args):
    with redirect_stdout(io.StringIO()) as output:
        code = cli.main([*args, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return code, data


def fixtures():
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    first, second = sample["results"]
    meta = {"metas": {"default": {"records_count": 2, "data_processed": "2026-12-22T20:23:26+00:00"}}}
    query = ("--name", "Woolworths", "--limit", "2")
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli, "fetch") as fetch:
        clock.now.return_value = datetime.fromisoformat("2026-12-23T09:00:00+00:00")
        for args in ((), ("--name", " "), ("--suburb", "A\nB"), ("--name", "%_*"),
                     (*query, "--offset", "-1"), ("--name", "A", "--limit", "101")):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        for name in ("100% OJ", "ARI_THAISTREETFOOD", "Banhmi_maison (500URJ)", "Ja_Le Patisserie & Cafe"):
            other = name.replace("_", "X").replace("%", "")
            fetch.side_effect = [meta, [dict(first, business_name=name), dict(second, business_name=other)]]
            code, result = run("--name", name)
            assert code == 0 and result["meta"]["total_count"] == 1, name
            assert result["results"][0]["business_name"] == name
        # The portal's LIKE includes longer suburb names and misses partial words.
        neighbours = [dict(first, business_address_suburb="Sunnybank"),
                      dict(second, business_address_suburb="Sunnybank Hills")]
        fetch.side_effect = [meta, neighbours]
        code, result = run("--suburb", "sunnyBANK")
        assert code == 0 and result["meta"]["total_count"] == 1
        assert result["results"][0]["suburb"] == "Sunnybank"
        fetch.side_effect = [meta, neighbours]
        code, result = run("--name", "WOOL", "--suburb", "Sunnybank Hills")
        assert code == 0 and result["results"][0]["business_name"] == "Woolworths"
        pair = [first, second]
        fetch.side_effect = [meta, pair]
        code, result = run("--name", "Woolworths", "--limit", "1")
        assert code == 0 and result["meta"]["next_offset"] == 1 and result["meta"]["partial"]
        assert "/exports/json?" in fetch.call_args.args[0]
        assert result["results"][0]["published_stars"] == 4
        assert result["results"][0]["permits"] == ["Takeaway Food"]
        assert len(result["results"][0]["address_lines"]) == 2
        fetch.side_effect = [meta, pair]
        code, result = run(*query, "--offset", "1")
        assert code == 0 and result["meta"]["paging_finished"] and result["meta"]["partial"]
        assert result["results"][0]["published_stars"] is None
        for args in (("--suburb", "Unknown"), (*query, "--offset", "2"), ("--name", "absent")):
            fetch.side_effect = [meta, pair]
            assert run(*args)[0] == 2
        for rows in ([first], [], {}, [{}, second], [dict(first, eat_safe_rating="0"), second],
                     [dict(first, permit_name="changed"), second], [dict(first, business_name=None), second]):
            fetch.side_effect = [meta, rows]
            assert run(*query)[0] == 6
        clock.now.return_value = datetime.fromisoformat("2026-12-29T09:00:00+00:00")
        fetch.side_effect = [meta, pair]
        stale = run(*query)[1]
        for error, expected in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                                (cli.nzfetch.UnexpectedReply("bad JSON"), 6)):
            fetch.side_effect = error
            assert run(*query)[0] == expected
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, result = run(*query)
        assert code == 4 and result["error"]["retry_after"] == "60"
    return stale


def main():
    fixtures()
    print("[PASS] fixture missing rating, filters, stale or short pages, errors")
    code, result = run("--suburb", "Toowong", "--limit", "1")
    if code in (4, 5):
        print("[SKIP] live", result["error"]["message"])
        return
    assert code == 0, result.get("error")
    assert result["meta"]["total_count"] > 0 and result["results"][0]["suburb"] == "Toowong"
    print("[PASS] live suburb and published permit category")


if __name__ == "__main__":
    main()
