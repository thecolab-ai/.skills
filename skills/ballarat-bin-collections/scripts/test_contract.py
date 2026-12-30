#!/usr/bin/env python3
"""Offline coverage, privacy and source error checks."""
import io
import json
from contextlib import redirect_stdout
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import cli
from smoke_test import ARGS, INFO, NOW, SAMPLE, check_fixture, fixture
from contract_test import run_contract_test


EMPTY = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())


def check_redirects():
    body = b'{"total_count": 1, "total_count": 0, "results": []}'
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (
            json.dumps(INFO).encode() if url == cli.API else body, "", url)):
        assert cli.read(ARGS, NOW)["error"]["code"] == 6
    for visible in (0, "false", None):
        with patch.object(cli, "get", side_effect=[dict(INFO, data_visible=visible), EMPTY]):
            assert cli.read(ARGS, NOW)["error"]["code"] == 6

    def lookup(redirect):
        def reply(url, **kw):
            if url == cli.API:
                return json.dumps(INFO).encode(), "", url
            parts = urlsplit(url)
            query = "&".join(reversed(parts.query.split("&"))).replace("+", "%20")
            final = parts._replace(query=query).geturl()
            return json.dumps(EMPTY).encode(), "", redirect(final)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply):
            return cli.read(ARGS, NOW)

    result = lookup(lambda url: url)
    assert not result["results"] and "None listed" in result["meta"]["note"]
    for redirect in (lambda url: url.split("?")[0], lambda url: url.replace("where=", "ignored="),
                     lambda url: url.replace("offset=0", "offset=1"), lambda url: url + "&limit=0",
                     lambda url: url.replace("/records?", "/other?")):
        assert lookup(redirect)["error"]["code"] == 6
    with patch.object(cli, "get", side_effect=[dict(INFO, data_visible=False), EMPTY]):
        assert cli.read(ARGS, NOW)["error"]["code"] == 6


def check_paging():
    first, second = [dict(SAMPLE, results=[row]) for row in SAMPLE["results"]]
    with patch.object(cli, "PAGE", 1):
        data = fixture("--number", "2", pages=[first, second])
        assert data["meta"]["paging_complete"] and data["meta"]["matched_properties"] == 1
        assert data["results"][0]["nextgreen"] is None
        for broken in [first, dict(second, total_count=3), dict(second, results=[]), EMPTY]:
            assert fixture("--number", "1", pages=[first, broken])["error"]["code"] == 6
        copy = dict(first["results"][0], propnum="another")
        data = fixture(pages=[first, dict(second, results=[copy])])
        assert data["results"][0]["property_count"] == 2
    result = fixture(pages=[EMPTY])
    assert "error" not in result and result["results"] == [] and result["meta"]["street_records"] == 0
    for bad in ([], {}, dict(EMPTY, next="page2"), dict(EMPTY, total_count=False), dict(EMPTY, error="offline")):
        assert fixture(pages=[bad])["error"]["code"] == 6


def check_exact_names():
    row = SAMPLE["results"][0]
    village = dict(row, propnum="village", suburb="Example Village")
    north = dict(row, propnum="north", street="Example Road North")

    def lookup(rows):
        def fetch(url):
            if url == cli.API:
                return INFO
            where = parse_qs(urlsplit(url).query)["where"][0]
            # Token searches include longer names. Exact searches exclude them.
            matches = rows
            if 'lower(street) = "example road"' in where:
                matches = [r for r in matches if r["street"] == "Example Road"]
            if 'lower(suburb) = "example"' in where:
                matches = [r for r in matches if r["suburb"] == "Example"]
            return dict(total_count=len(matches), results=matches)

        with patch.object(cli, "get", side_effect=fetch):
            return cli.read(ARGS, NOW)

    data = lookup([village, row])
    assert "error" not in data and data["meta"]["street_records"] == 1, data
    assert lookup([north])["meta"]["street_records"] == 0


def check_filters():
    assert fixture("--number", "11")["error"]["code"] == 2
    assert fixture("--street", "%", pages=[])["error"]["code"] == 2
    assert "36 hours old" in fixture(now=NOW + timedelta(days=1))["meta"]["note"]
    row = SAMPLE["results"][0]
    for bad in [dict(row, nextwaste="2026-12-22"), dict(row, nextgreen="2027-04-30"),
                dict(row, suburb="Other"), {k: v for k, v in row.items() if k != "next_glass"}]:
        assert fixture(pages=[dict(total_count=1, results=[bad])])["error"]["code"] == 6
    unit = dict(row, address="63/125 Example Road\rEXAMPLE VIC 3350")
    with patch.object(cli, "get", side_effect=[INFO, dict(total_count=1, results=[unit])]) as fetch:
        data = cli.read(ARGS + ["--number", "63/125"], NOW)
        assert data["meta"]["number_filter"] and data["meta"]["matched_properties"] == 1
        assert "125" not in str(fetch.call_args_list) and "125" not in json.dumps(data)
        assert unit["propnum"] not in json.dumps(data) and "propnum" not in data["results"][0]


def check_street_spellings():
    for query, source in [("O’Neil Street", "O'Neil Street"), ("OLoughlins Road", "O'Loughlins Road"),
                          ("Ballarat–Carngham Road", "Ballarat - Carngham Road"),
                          ("Buninyong Mount Mercer Road", "Buninyong - Mount Mercer Road"),
                          ("“Ēxample” Road", "Example Road")]:
        row = dict(SAMPLE["results"][0], street=source, suburb="Example Hill", address=f"17 {source}\rVIC")
        with patch.object(cli, "get", side_effect=[INFO, dict(total_count=1, results=[row])]) as fetch:
            data = cli.read(["--street", query, "--suburb", "Exāmple—Hill", "--number", "17"], NOW)
            assert "error" not in data and data["meta"]["matched_properties"] == 1, data
            where = parse_qs(urlsplit(fetch.call_args.args[0]).query)["where"][0]
            assert f'lower(street) = "{source.lower()}"' in where and 'lower(suburb) = "example hill"' in where
            assert "17" not in where and "17 " + source not in json.dumps(data)
    for bad in ("“”", 'Road" OR 1=1', "Road%"):
        assert fixture("--street", bad, pages=[])["error"]["code"] == 2
    for query, listed in [("7 / 20", "7/20"), ("2a – 4", "2A-4"), ("2A-4", "2A — 4")]:
        row = dict(SAMPLE["results"][0], address=f"{listed} Example Road")
        pages = [dict(total_count=1, results=[row])]
        assert fixture("--number", query, pages=pages)["meta"]["matched_properties"] == 1
        assert fixture("--number", "2A/4", pages=pages)["error"]["code"] == 2


def check_odd_records():
    first, second = SAMPLE["results"]
    expected = fixture("--number", "2")["results"]
    for bad in (None, {}, dict(first, propnum=""), dict(first, street=None), dict(first, suburb=2)):
        pages = [dict(SAMPLE, results=[bad]), dict(SAMPLE, results=[second])]
        with patch.object(cli, "PAGE", 1), patch.object(cli, "get", side_effect=[INFO, *pages]) as fetch:
            data = cli.read(ARGS, NOW)
            assert data["results"] == expected, data
            meta = data["meta"]
            assert meta["paging_complete"] and meta["street_records"] == 2
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped_positions"] == [1]
            assert "positions [1]" in meta["note"] and "offset=1" in fetch.call_args.args[0]
        assert fixture(pages=[dict(total_count=1, results=[bad])])["error"]["code"] == 6
    wrong = dict(first, street="Example Road North")
    assert fixture(pages=[dict(SAMPLE, results=[wrong, second])])["error"]["code"] == 6
    for bad in (dict(wrong, propnum=None), dict(wrong, suburb=None),
                dict(first, suburb="Other", street=None)):
        data = fixture(pages=[dict(SAMPLE, results=[bad, second])])
        assert not data["results"] and data["error"]["code"] == 6, data


def check_partial():
    first, second = SAMPLE["results"]
    for bad in (dict(first, nextwaste="TBC"), dict(first, nextgreen="2026-12-01"),
                {k: v for k, v in first.items() if k != "zone"}):
        pages = [dict(SAMPLE, results=[bad, second])]
        data = fixture(pages=pages)
        assert "error" not in data, data
        meta = data["meta"]
        assert meta["paging_complete"] and meta["partial"] and "Partial" in meta["note"]
        assert meta["street_records"] == 2 and meta["matched_properties"] == 1
        assert meta["skipped_count"] == 1 and meta["skipped_positions"] == [1]
        assert data["results"] == fixture("--number", "2")["results"]
        failed = fixture("--number", "1", pages=pages)
        assert failed["error"]["code"] == 6 and not failed["results"]
        assert first["address"] not in str(failed) and first["propnum"] not in str(failed)
        assert not fixture("--number", "2", pages=pages)["meta"]["partial"]


def check_missing_address():
    first, second = SAMPLE["results"]
    for address in (None, " ", 1, "\rEXAMPLE VIC 3350"):
        pages = [dict(SAMPLE, results=[dict(first, address=address), second])]
        for args in ([], ["--number", "2"]):
            data = fixture(*args, pages=pages)
            assert "error" not in data, data
            meta = data["meta"]
            assert meta["partial"] and meta["skipped_positions"] == [1]
            assert meta["street_records"] == 2 and meta["matched_properties"] == 1
            assert data["results"] == fixture("--number", "2")["results"]
        assert fixture("--number", "1", pages=pages)["error"]["code"] == 6


def check_errors():
    for error, code in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="30"), 4),
                        (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=error), redirect_stdout(out):
            assert cli.main(ARGS + ["--json"]) == code
        data = json.loads(out.getvalue())
        assert not data["results"] and data["error"]["code"] == code
        if isinstance(error, cli.nzfetch.RateLimited):
            assert data["error"]["retry_after"] == "30"


if __name__ == "__main__":
    check_fixture()
    check_redirects()
    check_paging()
    check_exact_names()
    check_filters()
    check_street_spellings()
    check_odd_records()
    check_partial()
    check_missing_address()
    check_errors()
    print("[PASS] street schedules, missing services, local filters, paging and failures")
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
