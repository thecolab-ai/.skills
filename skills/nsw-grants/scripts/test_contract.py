#!/usr/bin/env python3
"""Offline NSW grant finder contracts."""
from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, WHEN, fixtures, invoke
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    sample = deepcopy(SAMPLE)
    sample["hits"]["hits"][0]["fields"].update(title=["Program\u200b Round 2026–27"],
                                               field_summary=["You’re cost‑of‑living"])
    for q in ("Program Round 2026-27", "you're cost-of-living"):
        assert invoke("--search", q, responses=[sample])["results"][0]["title"] == "Program Round 2026–27"
    assert invoke("--search", "ART galleries")["meta"]["returned"] == 1
    assert not invoke("--search", "unknown subject xyz")["results"]
    invoke("--search", " ", expected=2)
    invoke("--filter", "bad", expected=2)
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    assert invoke(responses=[empty])["meta"]["total_grants"] == 0
    a, b = deepcopy(SAMPLE), deepcopy(SAMPLE)
    a["hits"]["hits"] = a["hits"]["hits"][:2]
    b["hits"]["hits"] = b["hits"]["hits"][2:]
    with patch.object(cli, "SIZE", 2):
        assert invoke(responses=[a, b])["meta"]["returned"] == 4
        invoke(responses=[a, a], expected=6)
        invoke(responses=[a, empty], expected=6)
        invoke(responses=[a, cli.nzfetch.FetchError("timeout")], expected=5)
    invoke(responses=[a], expected=6)
    for malformed in (dict(SAMPLE, timed_out=True), dict(SAMPLE, _shards={"failed": 1}),
                      dict(SAMPLE, hits={}), {}):
        invoke(responses=[malformed], expected=6)
    for changes in ({"grant_date_range": [{"gte": "2027"}]}, {"grant_date_range": []},
                    {"grant_date_range": [{"gte": "1585029600000", "lte": "1600000000000"}]},
                    {"title": []}, {"status": [1]}, {"title": "X"}, {"url": ["https://example.org"]},
                    {"field_summary": "X"}, {"url": ["/grants-and-funding/../unrelated"]}):
        broken = deepcopy(SAMPLE)
        bad = broken["hits"]["hits"][1]
        bad["fields"].update(changes)
        data = invoke(responses=[broken])
        assert data["meta"]["partial"] and data["meta"]["skipped_grant_ids"] == [bad["_id"]]
        assert len(data["results"]) == 3
    for hit in broken["hits"]["hits"]:
        del hit["fields"]["grant_date_range"]
    invoke(responses=[broken], expected=6)
    invoke(responses=[cli.nzfetch.Blocked("403")], expected=4)
    limited = invoke(responses=[cli.nzfetch.RateLimited("429", retry_after="15")], expected=4)
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(report))


def check_empty_listing():
    from contextlib import redirect_stdout
    from io import StringIO

    raw = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    empty = json.loads(raw)
    url = cli.SEARCH
    args = []
    for flags in (["--json"], []):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", url)), redirect_stdout(StringIO()) as out:
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "listed" in out.getvalue().lower()

    for reply in (dict(empty, timed_out=True), dict(empty, terminated_early=True),
                  dict(empty, _shards=dict(empty["_shards"], failed=1)),
                  dict(empty, _shards=dict(empty["_shards"], failed=False)),
                  dict(empty, _shards=dict(empty["_shards"], skipped=6)),
                  dict(empty, _shards=dict(empty["_shards"], skipped=-1)),
                  dict(empty, hits=dict(empty["hits"], max_score=1)), dict(empty, next="page2"),
                  dict(empty, message="maintenance"), {"message": "maintenance"}):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(reply).encode(), "", url)):
            assert cli.lookup(args)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "", cli.URL)):
        assert cli.lookup(args)["error"]["code"] == 6
    canonical = url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (b"", "", canonical), (raw, "", canonical)]) as fetch:
        result = cli.lookup(args)
        assert "error" not in result and result["results"] == [] and fetch.call_count == 2
        first, second = fetch.call_args_list
        assert second.args == (canonical,) and first.kwargs["data"] == second.kwargs["data"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            (raw, "", canonical), (raw, "", url)]) as fetch:
        assert cli.lookup(args)["error"]["code"] == 6 and fetch.call_count == 2


def check_answers():
    sample = deepcopy(SAMPLE)
    hits = sample["hits"]["hits"]
    values = [
        dict(grant_amount=["up-to"], grant_amount_max=[1000]),
        dict(grant_amount=["range"], grant_amount_min=[1], grant_amount_max=[2],
             grant_amount_text=["Varies by project"]),
        dict(grant_amount=["range"], grant_amount_min=[50000], grant_amount_max=[300000]),
        dict(grant_amount=["from"], grant_amount_min=[50]),
    ]
    for hit, extra in zip(hits, values):
        hit["fields"].update(extra)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(json.dumps(sample).encode(), "", cli.SEARCH)) as fetch:
        results = cli.lookup([], WHEN)["results"]
        requested = json.loads(fetch.call_args.kwargs["data"])["fields"]
        assert all(k in requested for extra in values for k in extra) and "grant_amount_single" in requested
    amounts = {r["title"]: r["funding"] for r in results}
    assert [amounts[hit["fields"]["title"][0].strip()] for hit in hits] == [
        "Up to $1,000", "Varies by project", "From $50,000 to $300,000", "From $50"]
    assert cli.funding(dict(grant_amount=["single-figure"], grant_amount_single=[400000])) == "$400,000"
    assert cli.funding(dict(grant_amount=["single-figure"], grant_amount_single=[0])) is None
    assert cli.funding(dict(grant_amount=["range"], grant_amount_min=[0], grant_amount_max=[10000])) == "Up to $10,000"
    assert all(row["funding"] is None for row in invoke()["results"])
    from contextlib import redirect_stdout
    from io import StringIO
    with patch.object(cli, "lookup", return_value=invoke(responses=[sample])), redirect_stdout(StringIO()) as out:
        assert cli.main([]) == 0 and "Finder funding Varies by project" in out.getvalue()
    hits[0]["fields"]["grant_amount_max"] = [True]
    assert invoke(responses=[sample])["results"][-1]["funding"] is None
    del hits[1]["fields"]
    hits[2] = None
    result = invoke(responses=[sample])
    assert len(result["results"]) == 2 and result["meta"]["skipped_count"] == 2
    assert hits[1]["_id"] in result["meta"]["skipped_grant_ids"]
    assert "3" in result["meta"]["skipped_grant_ids"][1]
    invoke("--search", "unknown", responses=[sample], expected=6)


if __name__ == "__main__":
    check_answers()
    check_empty_listing()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    main()
