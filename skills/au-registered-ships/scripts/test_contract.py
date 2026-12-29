#!/usr/bin/env python3
"""Check the AMSA workbook boundaries, dates and errors."""
import json
import io
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from unittest.mock import patch

from smoke_test import BLOCK, ROOT, cli, fixture, fixtures, invoke, workbook, PAGE
from contract_test import audit_skill


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_empty():
    header = json.dumps(json.loads(BLOCK)[:1])
    empty = workbook(header)
    data = fixture(0, "--official", "863879", blob=empty)
    assert data["results"] == [] and data["meta"]["workbook_rows"] == 0
    assert "No ships listed" in data["meta"]["warning"]
    with (patch.object(cli.time, "sleep"), patch.object(cli, "fetch_text", return_value=PAGE),
          patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (empty, "", url)),
          redirect_stdout(io.StringIO()) as out):
        assert cli.main([]) == 0
    assert "No ships listed" in out.getvalue() and data["meta"]["source_url"] in out.getvalue()
    fixture(2, "--page", "2", blob=empty)
    fixture(6, redirect=cli.URL)
    fixture(6, blob=workbook(header, bounds="A1:H8"))


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url + "/")):
        assert cli.fetch_text(url) == "page"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b"page", "text/html", url.rsplit("/", 1)[0])):
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Redirect to parent page accepted")


def check_filters():
    rows = fixture(0)["results"]
    assert fixture(0, "--imo", " imo 9936587 ")["results"] == rows[5:6]
    assert fixture(0, "--status", "provisional")["results"] == rows[1:2]
    assert fixture(0, "--type", "“Rō—Ro”", "--home-port", "Devonport")["results"] == rows[3:]
    assert fixture(0, "--type", "Ferry", "--status", "REGISTERED")["results"] == rows[3:5]
    for args in (("--type", " ’ "), ("--status", "Pending"), ("--imo", "IMO 12345678")):
        assert "workbook_rows" not in fixture(2, *args)["meta"]
    miss = fixture(2, "--status", "Provisional", "--type", "ferry")["meta"]
    assert not miss["partial"] and miss["workbook_rows"] == 7 and miss["total"] == 0
    assert miss["source_url"].endswith("21.12.2026.xlsx")


def check_ambiguous_official():
    # A second B2 cell conflicts with the official number on a different row.
    output = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(workbook())) as source, zipfile.ZipFile(output, "w") as target:
        for path in source.namelist():
            contents = source.read(path)
            if path == "xl/worksheets/sheet1.xml":
                contents = contents.replace(b'<c r="D2"', b'<c r="B2"><v>857310</v></c><c r="D2"')
            target.writestr(path, contents)
    blob = output.getvalue()
    data = fixture(6, "--official", "857310", blob=blob)
    assert [s["row"] for s in data["meta"]["skipped"]] == [2, 4]
    assert fixture(0, blob=blob)["meta"]["returned"] == 5


def check_partial():
    raw = json.loads(BLOCK)
    raw[1]["C"] = None
    assert fixture(0, blob=workbook(json.dumps(raw)))["results"][0]["imo_number"] is None
    raw[1]["D"] = None
    for changed, indices in (
        (json.dumps(raw), [1]),
        (BLOCK.replace("857530", "857310"), [1, 3]),
        (BLOCK.replace("Provisional", "New"), [2]),
        (BLOCK.replace("9936587", "99"), [6]),
        (BLOCK.replace("212.1", "unknown"), [6, 7]),
        (BLOCK.replace("1998", "2098"), [4, 5]),
    ):
        blob = workbook(changed)
        data = fixture(0, blob=blob)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == len(indices)
        assert meta["workbook_rows"] == 7 and meta["total"] == len(data["results"]) == 7 - len(indices)
        assert [(r["row"], r["ship_name"]) for r in meta["skipped"]] == [(i+1, raw[i]["A"]) for i in indices]
        assert all(r["reason"] for r in meta["skipped"])
        missing = fixture(6, "--official", meta["skipped"][0]["official_number"], blob=blob)
        assert missing["meta"]["skipped"] == meta["skipped"]
        assert fixture(6, "--page", "2", blob=blob)["meta"]["partial"]
    fixture(6, blob=workbook(json.dumps(raw[:2])))
    with (patch.object(cli.time, "sleep"), patch.object(cli, "fetch_text", return_value=PAGE),
          patch.object(cli, "datetime", wraps=datetime) as clock,
          patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (blob, "", url)),
          redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err):
        clock.now.return_value = datetime(2026, 12, 23)
        assert cli.main(["--official", "857530"]) == 0
        assert "ADAMANT II" in out.getvalue() and "2 skipped" in err.getvalue()
        assert "SPIRIT OF TASMANIA II" in err.getvalue() and "857102" in err.getvalue()


if __name__ == "__main__":
    check_redirects()
    check_empty()
    check_filters()
    check_ambiguous_official()
    check_partial()
    report = audit_skill(ROOT)
    old = fixture(0, page=PAGE.replace("21.12", "21.05"))
    assert "over 60 days" in old["meta"]["warning"]
    fixtures()
    for changed in ("", PAGE[:-10], PAGE.replace("metres", "feet"),
                    PAGE.replace("21.12", "25.12"), PAGE.replace("/sites/", "//example.net/sites/")):
        fixture(6, page=changed)
    for blob in (b"", workbook()[:-40], workbook(bounds="A1:H7"), workbook(BLOCK.replace("Ship name", "ID"))):
        fixture(6, blob=blob)
    for args in (("--invalid",), ("--name", " "), ("--official", "1234"), ("--imo", "AAAAAAA"),
                 ("--name", "Nonexistent"), ("--home-port", "Imaginary"), ("--page", "2"),
                 ("--official", "863879", "--imo", "9158446")):
        fixture(2, *args)
    for failure, expected in ((cli.nzfetch.FetchError("timeout"), 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli, "fetch_text", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
