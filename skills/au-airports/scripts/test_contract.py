#!/usr/bin/env python3
"""Offline airport counts, date, schema, spatial and failure tests."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import fixture
from contract_test import audit_skill


def probe(expected, data, *args, failure=None):
    with patch.object(cli, "fetch_text", side_effect=failure or [data["html"], data["csv"]]), \
            redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    result = json.loads(out.getvalue())
    assert code == expected, result
    assert result["meta"]["source_url"] == cli.URL and result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    data = fixture()
    found = probe(0, data, "--name", "melbourne", "--state", "vic", "--limit", "1")
    assert found["meta"]["total"] == 2 and found["meta"]["truncated"] and len(found["results"]) == 1
    assert probe(0, data, "--code", "syd")["results"][0]["icao_code"] == "YSSY"
    assert probe(0, data, "--scheduled")["meta"]["total"] == 3
    area = probe(0, data, "--bbox", "144.78,-37.76,144.88,-37.63", "--format", "geojson")
    assert area["features"][0]["geometry"]["coordinates"] == [144.837898, -37.670732]
    for args in ([], ["--code", "ZZZ"], ["--state", "HI"], ["--bbox", "1,nan,3,4"], ["--name", "  "]):
        probe(2, data, *args)
    probe(6, dict(data, csv=""), "--scheduled")
    alias = data["csv"].replace("MEL,,,,,", "MEL,,,,Tullamarine,").replace("27322,YALG", "27322,AU-0539")
    sample = dict(data, csv=alias)
    result = probe(0, sample, "--name", "“Tūllamarine”", "--state", "VIC")["results"]
    assert len(result) == 1 and result[0]["keywords"] == "Tullamarine" and result[0]["ident"] == "YMML"
    assert probe(0, sample, "--code", "au–0539")["results"][0]["ident"] == "AU-0539"
    assert probe(0, sample, "--code", "“SȲD”")["results"][0]["ident"] == "YSSY"
    for wrong in ("SYD-", "AU--0539", "AU 0539"):
        probe(2, sample, "--code", wrong)
    probe(2, sample, "--code", "’")
    probe(6, dict(data, csv=data["csv"].replace("iata_code", "other")), "--scheduled")
    probe(6, dict(data, csv=data["csv"].replace("Australia", "unknown")), "--scheduled")
    for old, new in (("2025-01-30", "2999-01-30"), ("YMML", "YSSY"), ("Sydney", "S�dney"),
                     ("151.177002", "NaN"), (",1,YSSY", ",,YSSY"), ("27145,YSSY", "YSSY")):
        assert old in data["csv"]
        broken = dict(data, csv=data["csv"].replace(old, new))
        result = probe(0, broken, "--scheduled")
        meta = result["meta"]
        assert meta["partial"] and meta["country_rows"] == 4 and meta["skipped_count"] == len(meta["skipped"])
        assert "row 1" in meta["skipped"][0] and meta["skipped"][0] in meta["warning"]
        assert [r["ident"] for r in result["results"]] == (["YMAV"] if old == "YMML" else ["YMML", "YMAV"])
        assert meta["total"] == 3 - meta["skipped_count"]
        assert "Skipped" in probe(6, broken, "--code", "SYD")["error"]["message"]
    bad = dict(sample, csv=alias.replace("151.177002", "NaN"))
    geo = probe(0, bad, "--name", "Tullamarine", "--format", "geojson")
    assert geo["meta"]["skipped"] == ["row 1 (YSSY)"]
    assert geo["features"][0]["properties"]["keywords"] == "Tullamarine"
    with patch.object(cli, "fetch_text", side_effect=[bad["html"], bad["csv"]]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--name", "Tullamarine"]) == 0
    assert "Tullamarine" in out.getvalue() and "row 1 (YSSY)" in out.getvalue()
    for old, new in ((">4<", ">5<"), ("</html>", ""), ("<html>", '<html><a rel="next">'),
                     ("<html>", "<html><link rel = 'next' href='?page=2'>")):
        probe(6, dict(data, html=data["html"].replace(old, new)), "--scheduled")
    probe(4, data, "--scheduled", failure=cli.nzfetch.Blocked("403"))
    limited = probe(4, data, "--scheduled", failure=cli.nzfetch.RateLimited("429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"
    probe(5, data, "--scheduled", failure=cli.nzfetch.FetchError("timeout"))
    return 0


def check_empty():
    data = fixture()
    page = data["html"].replace(">4<", ">0<")
    header = data["csv"].splitlines()[0]
    empty = dict(data, html=page, csv=header)
    result = probe(0, empty, "--scheduled")
    assert result["results"] == [] and "No airports listed" in result["meta"]["warning"]
    with patch.object(cli, "fetch_text", side_effect=[page, header + "\r\n"]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--code", "SYD"]) == 0
    assert "No airports listed" in out.getvalue() and cli.URL in out.getvalue()
    for message in ("Service unavailable", "<link rel='next' href='?page=2'>"):
        probe(6, dict(empty, html=page.replace("</html>", message + "</html>")), "--scheduled")
    probe(6, dict(empty, csv=header + "\nBroken"), "--scheduled")
    probe(6, dict(fixture(), csv=header), "--scheduled")
    probe(6, dict(fixture(), html=page), "--scheduled")


def check_redirects():
    sample = fixture()
    for final, code in ((cli.URL, 0), (cli.INDEX, 6)):
        replies = [(sample["html"].encode(), "text/html", cli.INDEX.rstrip("/")),
                   (sample["csv"].encode(), "text/csv", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(io.StringIO()):
            assert cli.main(["--code", "SYD", "--json"]) == code


if __name__ == "__main__":
    check_redirects()
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bāy–2026") == cli.plain("Hawkes Bay 2026")
    assert cli.plain(" \u200b’ ") == ""

    raise SystemExit(main())
