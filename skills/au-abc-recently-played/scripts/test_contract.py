#!/usr/bin/env python3
"""Offline station, record, completeness and freshness checks."""
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timedelta
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import SAMPLE, NOW, fixture
from contract_test import audit_skill


def invoke(code=0, feed=SAMPLE, station="triplej", now=NOW, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli, "fetch_json", return_value=feed, side_effect=failure
    ) as fetch, redirect_stdout(out):
        clock.now.return_value = now
        assert cli.main([station, "--json"]) == code, out.getvalue()
        if code == 2:
            fetch.assert_not_called()
    d = json.loads(out.getvalue())
    assert d["meta"]["retrieved_at"].endswith("Z") and d["meta"]["source_url"].startswith(cli.API)
    if code:
        assert d["error"]["code"] == code and not d["results"]
    return d


def checks():
    fixture()
    for station in cli.STATIONS:
        sample = deepcopy(SAMPLE)
        for row in sample["items"]:
            row["service_id"] = station
        m = invoke(feed=sample, station=station)["meta"]
        assert m["station"] == station and m["total"] == 2 and not m["partial"] and m["paging_complete"]
        assert f"station={station}&limit=25" in m["source_url"]
    for bad in ("", "abc", "triplej&limit=1"):
        invoke(2, station=bad)
    for feed in (dict(SAMPLE, error="maintenance"), dict(SAMPLE, next="page2"), None, {}, dict(SAMPLE, items=[]), dict(SAMPLE, offset=25), dict(SAMPLE, limit=1),
                 dict(SAMPLE, total=3), dict(SAMPLE, items=SAMPLE["items"][::-1])):
        invoke(6, feed)
    assert "two hours old" in invoke(now=NOW + timedelta(hours=2))["meta"]["note"]
    invoke(6, station="doublej")
    for key, value in (("summary", {}), ("summary", {"artist": " ", "title": "A"}), ("arid", None),
                       ("played_time", "2026-04-04T15:00:00+00:60"), ("entity", "Other"),
                       ("played_time", "2026-04-04T16:03:00Z"), ("service_id", "doublej")):
        sample = deepcopy(SAMPLE)
        sample["items"][0][key] = value
        doc = invoke(feed=sample)
        assert [r["play_id"] for r in doc["results"]] == ["sampleA"]
        assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 1
        assert doc["meta"]["skipped"][0].startswith("Play 1")
    full = dict(SAMPLE, total=10000, items=[dict(SAMPLE["items"][0], arid=str(i)) for i in range(25)])
    m = invoke(feed=full)["meta"]
    assert m["returned"] == 25 and m["partial"] and not m["paging_complete"]
    full["items"][1]["arid"] = "0"
    assert invoke(feed=full)["meta"]["skipped_count"] == 2
    full["items"][1]["arid"] = " 0 "
    assert invoke(feed=full)["meta"]["skipped_count"] == 2
    invoke(4, failure=cli.nzfetch.Blocked("403"))
    assert invoke(4, failure=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))


def check_details():
    from contextlib import redirect_stderr
    with (patch.object(cli, "fetch_json", return_value=SAMPLE),
          patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stderr(io.StringIO()) as err):
        clock.now.return_value = NOW + timedelta(hours=3)
        assert cli.main(["triplej", "--search", "absent"]) == 2
        assert "over two hours old" in err.getvalue()
    feed = deepcopy(SAMPLE)
    a, b = feed["items"]
    a.update(summary=dict(artist="Dūo", title="Percy’s Day–Off"),
             release=dict(title="Selected", release_year="2024"),
             recording=dict(artists=[dict(name="Dūo", is_australian=True), dict(name="Other", is_australian=1)],
                            releases=[dict(title="Other")]))
    b.update(recording=dict(releases=[dict(title="Only")]))
    rows = invoke(feed=feed, station="Triple J")["results"]
    assert rows[0]["release_title"] == "Selected" and rows[0]["release_year"] == "2024"
    with patch.object(cli, "fetch_json", return_value=feed), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["triplej", "--search", "Duo"]) == 0
    assert "Selected (2024) | Dūo" in out.getvalue() and "Only" not in out.getvalue()
    assert rows[0]["australian_artists"] == ["Dūo"] and rows[1]["release_title"] == "Only"
    b["recording"]["releases"].append(dict(title="Another"))
    a["release"] = "invalid"
    first, second = invoke(feed=feed)["results"]
    assert first["release_title"] is None and first["release_source"] is None
    assert second["release_title"] == "Only" and second["release_source"] == "recording"
    assert cli.station_code("Triple J Unearthed") == "unearthed"
    assert cli.station_code("Dōuble–J") == "doublej"
    with patch.object(cli, "fetch_json", return_value=feed):
        for query in ("Percy's Day-off", "duo"):
            doc = cli.lookup(["triplej", "--search", query])
            assert doc["meta"]["returned"] == 1 and doc["results"][0]["title"] == "Percy’s Day–Off"
        for query in ("unknown", "’ "):
            assert cli.lookup(["triplej", "--search", query])["error"]["code"] == 2
        a.pop("summary")
        assert cli.lookup(["triplej", "--search", "duo"])["error"]["code"] == 6


def check_empty():
    empty = json.loads((Path(__file__).parents[1] / "tests/fixtures/empty.json").read_text())
    for bad in (dict(empty, next="page2"), dict(empty, error="maintenance"), dict(empty, offset=False),
                dict(empty, total=1), dict(empty, limit=25.0)):
        invoke(6, feed=bad)
    body = json.dumps(empty).encode()
    for target in (cli.API, cli.API + "?limit=25", cli.API + "?station=doublej&limit=25"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", target)):
            assert cli.lookup(["triplej"])["error"]["code"] == 6
    for flags in ([], ["--json"]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                body, "application/json", cli.API + "?limit=25&station=triplej")), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["triplej", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_details()
    check_empty()
    audit = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(audit))
    raise SystemExit(0 if audit["ok"] else 1)
