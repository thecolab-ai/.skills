#!/usr/bin/env python3
"""Check public teacher fields, expiry labels and local pagination offline."""
import io
from contextlib import redirect_stdout
import json
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = json.loads((SKILL / "tests" / "fixtures" / "teachers.json").read_text(encoding="utf-8"))
NAME = ["--surname", "Sample"]
NUMBER = ["--number", "000002"]


def read(args, response=PAGE):
    with patch.object(cli.nztime, "now", return_value=datetime(2025, 4, 1)):
        with patch.object(cli, "read_source", side_effect=[response]):
            return cli.run([*args, "--json"])


def fixtures():
    assert read(["--surname", "Sa\u0304mple"])["results"] == read(["--surname", "Sāmple"])["results"]
    data = read(NAME)
    a, b = data["results"]
    assert a["certificate_expiry"] is None and a["expiry_date_passed"] is None
    assert b["expiry_date_passed"] and b["certification_category"] == "Tūturu | Full"
    assert b["annotations"] == "Example note" and data["meta"]["retrieved_at"].endswith("Z")
    assert data["meta"]["paging_complete"] and data["meta"]["search"] == "Teacher"
    assert read(NUMBER, PAGE[:1])["results"] == [b]
    cancelled = dict(PAGE[0], registrationCategory="Cancelled", certificateExpiry=None)
    row, = read(NUMBER, [cancelled])["results"]
    assert row["certification_category"] == "Cancelled" and row["annotations"] == "Example note"
    assert row["certificate_expiry"] is None and row["expiry_date_passed"] is None
    mixed = read(NAME, [dict(cancelled, annotations=None), PAGE[1]])
    assert mixed["meta"]["total"] == 2 and mixed["results"][1]["annotations"] is None
    assert mixed["results"][1]["certificate_expiry"] is None and mixed["results"][0] == a
    assert read(NUMBER, [dict(cancelled, registrationCategory=None)])["error"]["code"] == 6
    assert read(NUMBER, [dict(cancelled, annotations=False)])["error"]["code"] == 6
    damaged = read(NAME, [PAGE[0], dict(PAGE[1], certificateExpiry="invalid")])
    assert damaged["results"] == [b] and damaged["meta"]["partial"]
    assert damaged["meta"]["skipped"] == [2] and damaged["meta"]["skipped_count"] == 1
    assert damaged["meta"]["skipped_records"] == [{"position": 2, "registration_number": "000001"}]
    with patch.object(cli, "read_source", return_value=[None, PAGE[0]]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(NUMBER) == 0 and "Skipped 1" in out.getvalue() and "000002" in out.getvalue()
    assert read(NUMBER, PAGE[:1] * 2)["error"]["code"] == 6
    assert damaged["meta"]["total"] == 2 and damaged["meta"]["next_page"] is None
    lat = [dict(PAGE[0], registrationCategory="LAT", certificateExpiry="2025-04-01")]
    result = read([*NUMBER, "--lat"], lat)
    assert result["meta"]["source_url"].endswith("reg=000002&lat=true")
    assert result["results"][0]["expiry_date_passed"] is False
    many = [dict(PAGE[0], registrationNumber=f"{i:06}") for i in range(21)]
    first, last = read(NAME, many), read([*NAME, "--page", "2"], many)
    assert first["meta"]["next_page"] == 2 and first["meta"]["total"] == 21
    assert last["meta"]["next_page"] is None and not last["meta"]["paging_complete"]
    assert len(last["results"]) == 1 and last["results"][0]["registration_number"] == "000020"


def check_number_conflict():
    valid = dict(PAGE[0], registrationNumber="123456")
    corrupt = dict(PAGE[1], registrationNumber=123456)
    for args in (["--number", "123456"], NAME):
        result = read(args, [valid, corrupt])
        assert not result["results"] and result["error"]["code"] == 6
        assert result["meta"]["skipped"] == [1, 2]
    assert read(NUMBER, [PAGE[0], corrupt])["results"] == read(NUMBER, PAGE[:1])["results"]


def check_names():
    entry = dict(PAGE[0], surName="O'Sample-Test", firstName="Ēxample")
    for given in ("E", "Example"):
        result = read(["--surname", "O’Sāmple–Test, " + given], [entry, PAGE[1]])
        row, = result["results"]
        assert row["surname"] == entry["surName"] and row["first_name"] == entry["firstName"]
        assert result["meta"]["skipped"] == [2]
        assert result["meta"]["source_url"].endswith("firstname=" + given + "&surname=O%27S%C4%81mple-Test")
    assert read(["--surname", "Sample, X"])["error"]["code"] == 6
    assert read(["--surname", "Sample, E", "--lat"], [dict(PAGE[0], registrationCategory="LAT")])["results"]
    for name in ("Sample,", "Sample,A,B", "Sample, %", "Sample, *", "S, J"):
        assert read(["--surname", name])["error"]["code"] == 2
    with patch.object(cli, "read_source", side_effect=[[], [dict(PAGE[0], surName="Sample Test")]]) as fetch:
        result = cli.run(["--surname", "Sample—Test"])
    assert fetch.call_count == 2 and result["results"][0]["surname"] == "Sample Test"
    assert result["meta"]["initial_source_url"].endswith("Sample-Test")
    assert result["meta"]["source_url"].endswith("Sample+Test") and "spaced" in result["meta"]["notice"]
    assert read(["--surname", "Sample–Test"], {})["error"]["code"] == 6


def hostile():
    for args in ([], ["--number", "1234"], ["--surname", "a"], [*NAME, "--page", "2"], [*NUMBER, "--page", "2"]):
        assert read(args)["error"]["code"] == 2
    assert read([*NAME, "--page", "2"], [])["error"]["code"] == 2
    assert read(NUMBER, PAGE[1:])["error"]["code"] == 6
    assert read([*NAME, "--lat"])["error"]["code"] == 6
    for bad in (None, {}, PAGE * 2, {"next": 1}, [{}], [dict(PAGE[0], certificateExpiry="2025-02-29")],
                [dict(PAGE[0], registrationCategory="")], [dict(PAGE[0], surName="Other")]):
        result = read(NAME, bad)
        assert not result["results"] and result["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        result = read(NAME, exc)
        assert result["error"]["code"] == code and not result["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "45"


def check_empty():
    empty = json.loads((SKILL / "tests/fixtures/empty.json").read_text())
    args = ["--surname", "Zzqxwkplm"]
    assert read(NUMBER, empty)["meta"]["total"] == 0
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli, "read_source", return_value=empty), redirect_stdout(out):
            assert cli.main([*args, *flags]) == 0, out.getvalue()[:300]
        text = out.getvalue()
        assert "no records listed" in text.lower(), text[:300]
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["retrieved_at"] and data["meta"]["source_url"]


def check_redirects():
    body = (SKILL / "tests/fixtures/empty.json").read_bytes()

    def read(destination, payload=body):
        def reply(url, **kwargs):
            return payload, "application/json", destination(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            data = cli.run(["--surname", "Zzqxwkplm", "--lat"])
        return data.get("error", {}).get("code", 0)

    def equivalent(url):
        path, query = url.split("?")
        return path + "/?" + "&".join(reversed(query.split("&")))

    damaged = json.dumps(PAGE).encode().replace(b"Example B", b"\xff")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (damaged, "application/json", url)):
        result = cli.run(NAME)
    assert result["meta"]["partial"] and result["meta"]["skipped"] == [1]
    assert len(result["results"]) == 1
    assert read(equivalent) == 0
    assert read(lambda url: url.split("?")[0]) == 6
    assert read(lambda url: url.split("&")[0]) == 6
    assert read(lambda url: url, b"") == 6
    assert read(lambda url: url.replace("&lat=true", "")) == 6


if __name__ == "__main__":
    check_number_conflict()
    check_redirects()
    check_empty()
    check_names()
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
