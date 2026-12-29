#!/usr/bin/env python3
"""Check directory parsing, incomplete searches and errors without network access."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

from smoke_test import ROWS, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


def check_redirects():
    url, sample = cli.URL, ROWS
    body = json.dumps(sample).encode()
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", canonical)):
        assert cli.fetch_page(url) == sample
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", url + "/archive")):
        try:
            cli.fetch_page(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    for invalid in (b"\xff", b"\\ud800"):
        damaged = json.dumps(ROWS).encode().replace(b"Mount Barker", invalid, 1)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(damaged, "application/json", cli.URL)):
            code, data = invoke()
            assert code == 0 and len(data["results"]) == 6
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
    duplicate = json.dumps(ROWS).replace('{"name":', '{"name": "Other", "name":', 1).encode()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(duplicate, "application/json", cli.URL)):
        code, data = invoke()
        assert code == 0 and len(data["results"]) == 6 and data["meta"]["skipped_count"] == 1
        assert "Mount Barker" in data["meta"]["skipped"][0] and "Other" in data["meta"]["skipped"][0]
    for broken in (b'[{"name":"a","name":"b"}]', b"[" * 1500 + b"]" * 1500):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken, "application/json", cli.URL)):
            assert invoke()[0] == 6
    fixture(6, "--name", "Cairns", rows=[])
    import cli
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    revesby = fixture(0, "--state", "New South Wales", "--suburb", "Revesby")["results"]
    assert revesby == fixture(0, "--state", "NSW")["results"]
    assert fixture(0, "--state", "‘Nōrthern–Territory’")["results"] == fixture(0, "--state", "NT")["results"]
    contacts = [ROWS[0] | {"fax": "02 5550 1234"}, ROWS[1] | {"fax": "invalid"}, ROWS[2] | {"fax": None}]
    data = fixture(0, rows=contacts)
    first, second, third = data["results"]
    assert first["phone"] is None and first["fax"] == "02 5550 1234"
    assert second["fax"] is None and data["meta"]["unknown"][1]["fields"] == ["fax"]
    assert "fax" not in third
    with patch.object(cli, "fetch_page", return_value=[contacts[2] | {"fax": "02 5550 1234"}]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "fax 02 5550 1234" in out.getvalue() and contacts[2]["number"] in out.getvalue()
    for args in (("--page", "2"), ("--postcode", "811"), ("--state", "xx"), ("--name", ""),
                 ("--type", "hospital"), ("--suburb", "Unknown"), ("--type", "private", "--state", "QLD")):
        fixture(2, *args)
    for data in (None, {}, [None], {"next": 2, "items": ROWS}, [{"unit": "Unknown"}]):
        fixture(6, rows=data)
    for damaged in (None, ROWS[0] | {"address": ""}, ROWS[0] | {"type": "Changed"}, ROWS[0] | {"name": 1}):
        rows = [damaged, *ROWS[1:]]
        meta = fixture(0, rows=rows)["meta"]
        assert meta["partial"] and meta["returned"] == 6 and meta["skipped_count"] == 1
        assert meta["skipped"][0].startswith("entry 1")
        fixture(6, "--name", "Mount Barker", rows=rows)
    fixture(6, "--postcode", "0811", "--suburb", "Tiwi")
    fixture(6, "--postcode", "2212", "--suburb", "Revesby")
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.UnexpectedReply("invalid JSON"), 6),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli, "fetch_page", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
