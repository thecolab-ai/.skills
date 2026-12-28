#!/usr/bin/env python3
"""Offline weekly commodity value checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, check_fixture
from contract_test import audit_skill


def run(expected, replies, *args):
    with patch.object(cli, "fetch_text", side_effect=replies), redirect_stdout(io.StringIO()) as stream:
        assert cli.main([*args, "--json"]) == expected
    data = json.loads(stream.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert not data["results"] and data["error"]["code"] == expected
    return data


def cases():
    check_fixture()
    chart, feed = SAMPLE["chart"], SAMPLE["feed"]
    for target, code in ((cli.FEED + "/", 0), (cli.CHART, 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                (chart.encode(), "", cli.CHART), (feed.encode(), "", target)]):
            assert cli.lookup([]).get("error", {}).get("code", 0) == code
    with patch.object(cli, "today", return_value=cli.date(2020, 7, 28)):
        data = run(0, [chart, feed], "--week", "2020-06-29")
        assert data["meta"]["stale_feed"] and "Stale" in data["meta"]["note"]
        assert data["results"][0]["week"] == "2020-06-29"
    with patch.object(cli, "today", return_value=cli.date(2020, 7, 5)):
        run(6, [chart, feed])
    for bad in ("", "Header\n", feed * 2, feed.replace("07-06", "07-13"),
                "Header\n" + feed, feed + "maintenance", feed.replace("07-06", "07-07")):
        run(6, [chart, bad])
    for field in ("Oceania CMV", "kgms", "false", "CMV.php"):
        run(6, [chart.replace(field, "different")])
    run(2, [], "--week", "2020-06-28")
    run(2, [], "--week", "unknown")
    run(2, [], "--page", "2")
    run(2, [], "--weeks", "53")
    run(2, [chart, feed], "--weeks", "3")
    run(2, [chart, feed], "--week", "2020-07-13")
    run(4, [cli.nzfetch.Blocked("blocked")])
    run(5, [chart, cli.nzfetch.FetchError("unavailable")])
    rate = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, [chart, rate])["error"]["retry_after"] == "60"


def partial_weeks():
    chart, feed = SAMPLE["chart"], SAMPLE["feed"]
    for bad in (feed.replace("6.12,", ""), feed.replace("6.12", "NaN"), feed.replace("6.12", "0"),
                feed.replace("6.12", '"broken'), feed.replace("6.12", "6_12")):
        doc = run(0, [chart, bad])
        assert doc["results"][0]["week"] == "2020-07-06"
        assert doc["meta"]["partial"] and doc["meta"]["skipped"] == ["2020-06-29"]
        missing = run(6, [chart, bad], "--week", "2020-06-29")
        assert missing["meta"]["skipped_count"] == 1 and "2020-06-29" in missing["error"]["message"]
    earlier = feed.splitlines()[0].replace("06-29", "06-22") + "\n"
    for bad, label in ((feed.replace("6.12", "bad"), "2020-06-29"),
                       (feed.replace("06-29", "06-99"), "Row 2")):
        doc = run(0, [chart, earlier + bad], "--weeks", "2")
        assert [row["week"] for row in doc["results"]] == ["2020-07-06"]
        assert doc["meta"]["total_weeks"] == 3 and doc["meta"]["returned"] == 1
        assert doc["meta"]["skipped"] == [label] and label in doc["meta"]["note"]
        run(6, [chart, earlier + bad], "--week", "2020-06-29")
    latest_bad = feed.replace("6.24", "inf")
    run(6, [chart, latest_bad])
    doc = run(0, [chart, latest_bad], "--weeks", "2")
    assert doc["meta"]["latest_data"] == "2020-07-06" and doc["results"][0]["week"] == "2020-06-29"
    assert doc["meta"]["skipped"] == ["2020-07-06"]
    assert not run(0, [chart, feed])["meta"]["partial"]


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    partial_weeks()
    cases()
    print(json.dumps(audit))
    raise SystemExit(0 if audit["ok"] else 1)
