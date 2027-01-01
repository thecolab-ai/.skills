#!/usr/bin/env python3
"""Exercise status differences, date checks and registry failures offline."""
import io
import json
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch

import cli
from smoke_test import DATA, ROOT, fixture
from contract_test import run_contract_test


def check(code=0, args=(), data=DATA, stamp="2026-12-22T10:00:05"):
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(cli.time, "sleep"), \
            patch.object(cli, "fetch", side_effect=[{"dataTimestamp": stamp}, data]):
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        d = cli.run([*args, "--json"])
    assert d.get("error", {}).get("code", 0) == code, d
    assert d["meta"]["retrieved_at"].endswith("Z") and d["meta"]["source_url"] == cli.URL
    if code:
        assert d["results"] == []
    return d


def study_details():
    assert "StudyType,Phase,LeadSponsorName" in cli.URL
    data = deepcopy(DATA)
    section = data["studies"][0]["protocolSection"]
    section["designModule"] = dict(studyType="INTERVENTIONAL", phases=["PHASE1", "PHASE2"])
    section["sponsorCollaboratorsModule"] = dict(leadSponsor=dict(name="Sample sponsor"))
    row, = check(data=data)["results"]
    assert row["study_type"] == "INTERVENTIONAL" and row["phases"] == ["PHASE1", "PHASE2"]
    assert row["lead_sponsor"] == "Sample sponsor"
    with patch.object(cli, "run", return_value=check(data=data)), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    for label in ("INTERVENTIONAL", "PHASE1, PHASE2", "Sample sponsor"):
        assert label in out.getvalue()
    section["designModule"] = dict(studyType="OBSERVATIONAL")
    del section["sponsorCollaboratorsModule"]
    observed, = check(data=data)["results"]
    assert observed["study_type"] == "OBSERVATIONAL"
    assert observed["phases"] is None and observed["lead_sponsor"] is None
    section["designModule"]["phases"] = ["NA"]
    assert check(data=data)["results"][0]["phases"] == ["NA"]


def damaged_details():
    data = deepcopy(DATA)
    section = data["studies"][0]["protocolSection"]
    section["sponsorCollaboratorsModule"] = dict(leadSponsor=dict(name="Sample sponsor"))
    for design in (None, {"phases": "PHASE3"}):
        section["designModule"] = design
        partial = check(args=["--city", "Taupō"], data=data)
        row, = partial["results"]
        assert row["nct_id"] == "NCT00000001" and row["locations"][0]["recruiting_rows"] == 2
        assert row["phases"] is None and row["lead_sponsor"] == "Sample sponsor"
        assert partial["meta"]["partial"] and "NCT00000001" in partial["meta"]["skipped"][0]
    section["designModule"] = dict(studyType="INTERVENTIONAL", phases=["PHASE1", None])
    section["sponsorCollaboratorsModule"]["leadSponsor"] = None
    partial = check(data=data)
    row, = partial["results"]
    assert row["study_type"] == "INTERVENTIONAL" and row["phases"] is row["lead_sponsor"] is None
    assert partial["meta"]["skipped_count"] == 2
    other = data["studies"][1]["protocolSection"]
    other["contactsLocationsModule"]["locations"][0]["status"] = "RECRUITING"
    mixed = check(data=data)
    assert mixed["results"][0] == row and mixed["results"][1]["nct_id"] == "NCT00000002"
    assert mixed["meta"]["skipped"] == ["NCT00000001 phases", "NCT00000001 lead sponsor"]


def study_search():
    for term in ("“NCT–00000001”", "nct 0000 0001", "‘00000001’"):
        assert check(args=["--search", term])["results"][0]["nct_id"] == "NCT00000001"
    check(2, ["--city", "&#8217;"])
    check(2, ["--search", "&nbsp;"])


def tests():
    fixture()
    d = check(args=["--search", "sample", "--city", "taupo"])
    assert d["meta"]["latest_data"] == "2026-12-22T10:00:05"
    assert len(d["results"][0]["locations"]) == 1
    assert check(args=["--search", "nct00000001"])["meta"]["returned"] == 1
    for args in (["--city", "Sydney"], ["--city", "Rotorua"], ["--search", " "],
                 ["--search", "comparison"], ["--page", "2"]):
        check(2, args)
    assert "stale" in check(stamp="2026-12-15T10:00:05")["meta"]["note"]
    for stamp in ("", "2026-12-25T10:00:05"):
        check(6, stamp=stamp)
    for damaged in (None, {}, dict(DATA, totalCount=3), dict(DATA, nextPageToken="more"),
                    dict(totalCount=0, studies=[], nextPageToken="more"), dict(DATA, studies=DATA["studies"][:1]*2)):
        check(6, data=damaged)
    for bad in (None, "invalid", "2027-01-03"):
        data = deepcopy(DATA)
        status = data["studies"][1]["protocolSection"]["statusModule"]
        status["lastUpdatePostDateStruct"]["date"] = bad
        d = check(data=data)
        assert d["meta"]["partial"] and d["meta"]["skipped"] == ["Study 2 (NCT00000002)"]
        check(6, ["--city", "Rotorua"], data)
    data = deepcopy(DATA)
    sites = data["studies"][0]["protocolSection"]["contactsLocationsModule"]["locations"]
    del sites[1]["status"]
    d = check(data=data)
    assert d["meta"]["skipped_count"] == 1 and d["results"][0]["locations"][0]["recruiting_rows"] == 1
    check(4, data=cli.nzfetch.Blocked("challenge"))
    limited = check(4, data=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    check(5, data=cli.nzfetch.FetchError("timeout"))


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")

def check_empty():
    version = {"dataTimestamp": "2026-12-22T10:00:05"}
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    check(6, data=dict(empty, error="unavailable"))
    for flags in (["--json"], []):
        args = ['--city', 'Rotorua'] + flags
        out = io.StringIO()
        with (patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[version, empty]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No studies listed" in text


def check_duplicate_fields():
    # A second array must never silently erase the first one.
    url = cli.URL
    empty = json.dumps(dict(totalCount=0, studies=[])).encode()
    conflict = b'{"studies":[{}],' + empty[1:]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(conflict, "application/json", url)):
        try:
            cli.fetch(url)
        except ValueError as exc:
            assert "Duplicate" in str(exc)
        else:
            raise AssertionError("Conflicting arrays accepted")


def check_redirects():
    url = cli.URL
    body = (ROOT / "tests/fixtures/empty.json").read_text()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (body.encode(), "application/json", url.replace("%20", "+"))
        assert cli.fetch(url) == json.loads(body)
        fetch.return_value = (body.encode(), "application/json", url.split("?")[0])
        try:
            cli.fetch(url)
        except ValueError as exc:
            assert "redirect" in str(exc).lower()
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    damaged_details()
    study_search()
    study_details()
    check_duplicate_fields()
    check_redirects()
    check_empty()
    tests()
    raise SystemExit(run_contract_test(ROOT))
