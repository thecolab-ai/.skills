#!/usr/bin/env python3
"""Offline council register filters, coverage and error handling."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INFO, SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


def check_filters():
    sample = [dict(SAMPLE[0], topic="Mayor’s report – café"), *SAMPLE[1:]]
    assert fixture("--search", "Mayor's report - cafe", rows=sample)["results"] == sample[:1]
    assert fixture("--search", "7.1 - Close")["results"] == [SAMPLE[1]]
    for args in ([], ["--number", " "], ["--search", ""], ["--meeting", "2026-02-29"],
                 ["--number", "absent"], ["--search", "meeting", "--limit", "0"],
                 ["--meeting", "2026-10-14", "--number", "R192/26"]):
        assert fixture(*args)["error"]["code"] == 2
    assert fixture("--number", "R51/26")["results"] == [SAMPLE[2]]
    rows = [SAMPLE[0], SAMPLE[1], dict(SAMPLE[0], resolution_description="Second part")]
    data = fixture("--number", "R192/26", rows=rows)
    assert data["results"] == [rows[0], rows[2]] and not data["meta"]["partial"]
    data = fixture("--search", "the", "--limit", "1", rows=rows)
    meta = data["meta"]
    assert meta["matched"] == 2 and meta["returned"] == 1 and meta["truncated"] and meta["partial"]


def check_printed_labels():
    for label in ("R107/16 LOST", "“r107/16”  lost", "r107/16\r\nLOST"):
        assert fixture("--number", label)["results"] == [SAMPLE[1]]
    assert fixture("--number", "R192/26 LOST")["error"]["code"] == 2
    with patch.object(cli, "get") as fetch:
        assert cli.read(["--number", "“”"])["error"]["code"] == 2
        fetch.assert_not_called()
    padded = dict(SAMPLE[0], resolution_number="R053/16")
    other = dict(padded, resolution_description="Second part")
    rows = [padded, other, SAMPLE[1]]
    data = fixture("--number", "R53/16", rows=rows)
    assert data["results"] == rows[:2] and "leading zeros" in data["meta"]["note"]
    assert fixture("--number", "R053/16", rows=rows)["results"] == rows[:2]
    exact = dict(padded, resolution_number="R53/16")
    assert fixture("--number", "R53/16", rows=[padded, exact, other])["results"] == [exact]
    ambiguous = dict(padded, resolution_number="R0053/16")
    error = fixture("--number", "R53/16", rows=[padded, ambiguous, other])["error"]
    assert error["code"] == 2 and "Multiple" in error["message"]


def check_number_punctuation():
    printed = dict(SAMPLE[0], resolution_number="R235/21`")
    other = dict(printed, resolution_number="R235/21")
    rows = [printed, other, SAMPLE[1]]
    for row in rows[:2]:
        assert fixture("--number", row["resolution_number"], rows=rows)["results"] == [row]
    for bad in ("R192/26-", "R1’92/26"):
        assert fixture("--number", bad)["error"]["code"] == 2


def check_optional_roles():
    old = [{key: row[key] for key in cli.FIELDS} for row in SAMPLE]
    data = fixture("--meeting", "2026-10-14", rows=old)
    assert data["results"] == [dict(old[0], moved=None, seconded=None, responsible_officer=None)], data
    assert data["meta"]["partial"] and data["meta"]["incomplete_records"] == 1
    assert data["meta"]["role_issue_positions"] == [1, 2, 3]
    assert data["meta"]["skipped_count"] == 0
    assert fixture("--number", "R51/26")["meta"]["role_issue_positions"] == []


def check_roles():
    row = dict(SAMPLE[0], responsible_officer="Example director")
    rows = [row, SAMPLE[1], dict(row, moved=["unexpected"])]
    data = fixture("--number", "R192/26", rows=rows)
    assert data["results"] == [row, dict(row, moved=None)]
    assert data["meta"]["skipped_positions"] == [] and data["meta"]["partial"]
    assert data["meta"]["role_issue_positions"] == [3]
    assert data["meta"]["incomplete_records"] == 0
    assert all(field in cli.EXPORT for field in ("moved", "seconded", "responsible_officer"))
    with patch.object(cli, "get", side_effect=[INFO, rows]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--number", "R192/26"]) == 0
    assert f"Moved by {row['moved']}" in out.getvalue()
    assert f"Seconded by {row['seconded']}" in out.getvalue()
    assert "Responsible officer Example director" in out.getvalue()
    assert "role" in out.getvalue() and "[3]" in out.getvalue()


def check_integrity():
    for bad in (None, {}, dict(SAMPLE[2], resolution_number=None, resolution_description="Unlabelled text"),
                dict(SAMPLE[0], meeting_date="2027-01-01"), dict(SAMPLE[0], topic=3)):
        data = fixture("--search", "Apologies", rows=[bad, *SAMPLE[:2]])
        assert data["results"] == [SAMPLE[0]]
        assert data["meta"]["partial"] and data["meta"]["skipped_positions"] == [1]
    for rows in ([], SAMPLE[:-1], [SAMPLE[2]] * 3, [{"changed": 1}] * 3, {"results": SAMPLE}):
        assert fixture("--number", "R192/26", rows=rows)["error"]["code"] == 6
    for stamp in ("2100-01-01T12:00:00+00:00", "2026-11-12", None):
        info = dict(INFO, metas={"default": dict(INFO["metas"]["default"], modified=stamp)})
        assert fixture("--search", "apologies", info=info)["error"]["code"] == 6


def check_errors():
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        out = io.StringIO()
        with patch.object(cli, "get", side_effect=[INFO, exc]), redirect_stdout(out):
            assert cli.main(["--number", "R192/26", "--json"]) == code
        data = json.loads(out.getvalue())
        assert data["error"]["code"] == code and not data["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "20"



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_redirects():
    landing = (json.dumps(INFO).encode(), "", cli.API)
    export = json.dumps(SAMPLE).encode()
    for final in (cli.API, cli.EXPORT.split("?")[0], cli.EXPORT + "&limit=1", cli.EXPORT.replace("topic", "other")):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[landing, (export, "", final)]):
            assert cli.read(["--search", "Apologies"])["error"]["code"] == 6
    encoded = cli.EXPORT.replace(",", "%2C")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[landing, (export, "", encoded)]):
        assert cli.read(["--search", "Apologies"])["results"] == SAMPLE[:1]


def check_empty():
    empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    info = dict(INFO, metas={"default": dict(INFO["metas"]["default"], records_count=0)})
    body = json.dumps(info).replace('"records_count": 0', '"records_count": 3, "records_count": 0')
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(body.encode(), "", cli.API), (b"[]", "", cli.EXPORT)]):
        assert cli.read(["--number", "R192/26"])["error"]["code"] == 6
    for visible in (0, "false", None):
        assert fixture("--number", "R192/26", rows=empty, info=dict(info, data_visible=visible))["error"]["code"] == 6
    for bad in (dict(info, data_visible=False), dict(info, error="offline"), INFO):
        assert fixture("--number", "R192/26", rows=empty, info=bad)["error"]["code"] == 6
    for flags in ([], ["--json"]):
        with patch.object(cli, "get", side_effect=[info, empty]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--number", "R192/26", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    assert fixture("--number", "absent", rows=[None, *SAMPLE[:2]])["error"]["code"] == 6


if __name__ == "__main__":
    check_redirects()
    check_empty()
    check_fixture()
    check_filters()
    check_printed_labels()
    check_number_punctuation()
    check_optional_roles()
    check_roles()
    check_integrity()
    check_errors()
    print("[PASS] register filters, coverage, duplicate labels, dates and upstream failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
