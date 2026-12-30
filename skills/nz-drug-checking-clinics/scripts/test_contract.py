#!/usr/bin/env python3
"""Offline coverage for the linked clinic calendar."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import json
import runpy
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures, sample
from contract_test import run_contract_test


def tests():
    fixtures()
    with patch.object(cli, "fetch_json", return_value=json.loads(PAGE)), redirect_stdout(io.StringIO()) as out:
        runpy.run_path(str(ROOT / "scripts/smoke_test.py"), run_name="__main__")
    assert "[PASS] fixture " in out.getvalue() and "[PASS] live " in out.getvalue()
    for bad in ("", " ", "Ohio", "Ō"):
        assert sample("--region", bad)["error"]["code"] == 2
    assert sample("--events", "--region", "One")["error"]["code"] == 2
    proc = subprocess.run([sys.executable, cli.__file__, "--page", "2", "--json"],
                          capture_output=True, timeout=5)
    assert proc.returncode == 2 and json.loads(proc.stdout)["error"]["code"] == 2
    assert sample(now=datetime(2028, 1, 1, tzinfo=timezone.utc))["results"] == []
    for bad in (None, {}, [], dict(json.loads(PAGE), next="page2"),
                PAGE.replace("Session End Time", "Finish"), PAGE.replace("ClinicData", "Sites")):
        assert sample(page=bad)["error"]["code"] == 6
    for bad in ("2026-01-03T23:61:00.000Z", "2026-01-03T21:00:00.000Z", "2026-01-04T02:00:00",
                "2026-01-04T02:00:00+00:60", "2026-01-04T02:01:00.000Z", "invalid"):
        data = sample(page=PAGE.replace("2026-01-04T02:00:00.000Z", bad))
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["Sample Hall (session rec1)"]
        assert len(data["results"]) == 2
    for field in ("Session Start Time", "Session End Time", "Clinic Data", "Date And Time"):
        page = json.loads(PAGE)
        del page["SingleAndMultiDayClinics"][0]["fields"][field]
        assert sample(page=page)["meta"]["skipped_count"] == 1
    for name in ("ClinicData", "SingleAndMultiDayClinics", "ClinicTypes", "Regions"):
        page = json.loads(PAGE)
        page[name].append(page[name][0])
        data = sample(page=page)
        assert data["meta"]["partial"] and data["results"][-1]["title"] == "Example Festival"
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("down"), 5),
                      (cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4)):
        failure = sample(page=exc)
        assert failure["error"]["code"] == code and not failure["results"]
        if exc.retry_after:
            assert failure["error"]["retry_after"] == "30"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

def check_empty_results():
    page = json.loads(PAGE)
    page["SingleAndMultiDayClinics"].clear()
    assert sample(page=page)["error"]["code"] == 6
    page["ClinicData"].clear()
    assert sample(page=page)["error"]["code"] == 6

    ended = json.loads((ROOT / "tests/fixtures/ended.json").read_text())
    now = datetime(2026, 12, 26, tzinfo=timezone.utc)
    raw = b'{"ClinicData":[],' + json.dumps(ended).encode()[1:]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "application/json", cli.URL)):
        assert cli.lookup([], now=now)["error"]["code"] == 6
    result = sample(page=ended, now=now)
    assert result["results"] == [] and result["meta"]["ended"] == 1
    assert "No current or future dated sessions listed" in result["meta"]["note"]
    ended["SingleAndMultiDayClinics"][0]["fields"]["Date And Time"] = "changed"
    assert sample(page=ended, now=now)["error"]["code"] == 6


def check_redirects():
    url = cli.URL
    reply = (b"{}", "application/json")
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, canonical)):
        assert cli.fetch_json(url) == {}
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(*reply, url.removesuffix("/") + "/maintenance")), \
            TestCase().assertRaisesRegex(ValueError, "Redirect"):
        cli.fetch_json(url)


def check_providers_and_search():
    page = json.loads(PAGE)
    clinic = page["ClinicData"][0]["fields"]
    clinic.update({"Provider Name": ["p1"], "Address": "Wānaka – King's Road"})
    provider = {"ID": "p1", "Provider Name": "Test provider ", "Clinic Data": ["recA", "other"]}
    page["Providers"].append({"id": "p1", "fields": provider})
    other = dict(clinic, ID="other", **{cli.DATES: ["copy"]})
    page["ClinicData"].append({"id": "other", "fields": other})
    times = dict(page["SingleAndMultiDayClinics"][0]["fields"], **{"Clinic Data": ["other"]})
    page["SingleAndMultiDayClinics"].append({"id": "copy", "fields": times})

    data = sample("--search", "Wanaka-King’s", "--region", "One", page=page)
    assert data["meta"]["total"] == 3 and data["meta"]["returned"] == 2
    assert all(r["providers"] == ["Test provider"] for r in data["results"])
    with patch.object(cli, "lookup", return_value=data), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Provided by Test provider" in out.getvalue()
    assert data["meta"]["skipped_count"] == 1 and "duplicates" in data["meta"]["skipped"][0]
    clinic["Provider Name"].append("unknown")
    assert sample(page=page)["meta"]["total"] == 4
    clinic["Provider Name"].pop()
    assert sample("--search", "Festival", "--events", page=page)["results"][0]["providers"] == []
    assert sample("--search", "wanaka", "--events", page=page)["error"]["code"] == 6
    assert sample("--search", " ’ ")["error"]["code"] == 2
    other["Subtitle"] = "Special session"
    assert sample(page=page)["meta"]["total"] == 4
    del other["Subtitle"]
    other["Provider Name"] = ["p2"]
    page["Providers"].append({"id": "p2", "fields": dict(provider, ID="p2", **{"Provider Name": "Second"})})
    assert sample(page=page)["meta"]["total"] == 4
    clinic["Provider Name"].append("p2")
    assert sample(page=page)["results"][2]["providers"] == ["Test provider", "Second"]
    provider["Clinic Data"] = []
    data = sample(page=page)
    assert data["meta"]["total"] == 4 and data["meta"]["skipped"] == ["Sample Hall (provider p1)"]
    assert data["results"][2]["providers"] == ["Second"]
    clinic["Provider Name"] = "p1"
    assert sample(page=page)["meta"]["skipped"] == ["Sample Hall (invalid provider links)"]
    # A damaged optional table must not erase the dated branch.
    data = sample(page=dict(json.loads(PAGE), Providers=None))
    assert data["results"] == sample()["results"] and data["meta"]["partial"]
    provider["Clinic Data"] = ["recA"]
    clinic["Provider Name"] = ["p1", None, "p1", "p2"]
    data = sample("--region", "One", page=page)
    assert [r["providers"] for r in data["results"]].count(["Test provider", "Second"]) == 2
    assert data["meta"]["skipped"] == ["Sample Hall (invalid provider links)"]


if __name__ == "__main__":
    check_providers_and_search()
    check_redirects()
    check_empty_results()
    tests()
    raise SystemExit(run_contract_test(ROOT))
