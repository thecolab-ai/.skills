#!/usr/bin/env python3
"""Offline directory checks."""
from contextlib import redirect_stdout
from datetime import date, datetime
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfoNotFoundError

import cli
from smoke_test import PAGE, DAY, fixture
from contract_test import audit_skill


def run(expected, args=(), page=PAGE):
    with (patch.object(cli, "fetch_page", side_effect=[page]),
          patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(StringIO()) as out):
        clock.now.return_value = datetime.combine(DAY, datetime.min.time())
        assert cli.main([*args, "--json"]) == expected
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert doc["error"]["code"] == expected and not doc["results"]
    return doc


def checks():
    fixture()
    run(6, page='<a href="?page=2" rel="nofollow NEXT">More</a>' + PAGE)
    run(0, page='<div data-rel="next"></div>' + PAGE)
    assert run(0, ("--area", "baRGO"))["results"][0]["phones"] == []
    assert run(0, ("Wires", "--area", "South Wales"))["meta"]["returned"] == 1
    assert run(0, page=PAGE.replace("h4", "h3"))["meta"]["returned"] == 3
    for args in [(" ",), ("unknown",), ("WIRES", "--area", "Bargo"), ("--species", " ")]:
        run(2, args)
    koala = run(0, ("--species", "‘Kōala’", "--area", "Bargo"))
    assert [r["name"] for r in koala["results"]] == ["Australian Wildlife Foundation"]
    assert "explicitly" in koala["meta"]["warning"]
    assert run(0, ("--species", "sea–snake"))["meta"]["returned"] == 1
    run(2, ("--species", "marine mammals"))
    run(2, ("WIRES", "--species", "koala"))
    run(2, ("--species", "bat"), PAGE.replace("Koalas", "Wombats"))
    exclusion = PAGE.replace("Far-north coast", "Far-north coast, excluding Bargo")
    matches = run(0, ("--area", "Bargo"), exclusion)
    assert [r["area_match_in_exclusion"] for r in matches["results"]] == [True, False]
    assert "only in exclusion" in matches["meta"]["warning"]
    changed = PAGE.replace(">www.seabirdrescue.org.au<", ">www.example.org<")
    contact = run(0, ("Seabird",), changed)["results"][0]
    assert contact["website_label"] == "www.example.org" and contact["website_host_mismatch"]
    assert contact["website"].endswith("www.seabirdrescue.org.au")
    assert not run(0, ("Seabird",))["results"][0]["website_host_mismatch"]
    for display in ("[www.example.org]", "www.example.org [old]"):
        odd = PAGE.replace(">www.seabirdrescue.org.au<", f">{display}<")
        contact = run(0, ("Seabird",), odd)["results"][0]
        assert contact["website_label"] == display and contact["website_host_mismatch"]
        assert contact["phones"] and contact["website"].endswith("www.seabirdrescue.org.au")
    for bad in ["", PAGE[:-8], PAGE.replace("2026", "2099"), PAGE.replace("Updated", "Changed"),
                PAGE.replace("Area:", "Regions:"), PAGE + '<a rel="next">Next</a>']:
        run(6, page=bad)
    for bad in [PAGE.replace("Area:", "Regions:", 1), PAGE.replace("Phone: ", "Phone: </li>", 1),
                PAGE.replace("Sea snakes</li>", "Sea snakes")]:
        meta = run(0, page=bad)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 2
        assert meta["skipped"][0]["name"] == "Australian Seabird and Turtle Rescue"
        run(6, ("seabird",), bad)
    assert "stale" in cli.parse(PAGE, date(2028, 1, 1))[1]["warning"]
    with patch.object(cli, "ZoneInfo", side_effect=ZoneInfoNotFoundError):
        assert "Australia/Sydney" in run(3)["error"]["message"]
    run(4, page=cli.nzfetch.Blocked("403"))
    run(5, page=cli.nzfetch.FetchError("timeout"))
    assert run(4, page=cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


def check_empty():
    empty = PAGE.split("<h3>", 1)[0] + "</section>" + PAGE.split("</section>", 1)[1]
    run(6, page=empty)
    for bad in (PAGE.replace("<h3>", "<h4>"), empty.replace("</section>", "Unavailable</section>"),
                empty.replace("</section>", "<a rel='next'>Next</a></section>")):
        run(6, page=bad)


def check_redirects():
    url = cli.URL
    alternate = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"sample", "text/plain", alternate)
        assert cli.fetch_page(url) == "sample"
        for final in (url + "/other", url + "?page=2"):
            fetch.return_value = (b"sample", "text/plain", final)
            try:
                cli.fetch_page(url)
            except ValueError as exc:
                assert "Redirect" in str(exc)
            else:
                raise AssertionError("Accepted a different source")


if __name__ == "__main__":
    check_redirects()
    check_empty()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["contacts", "specialities", "partial", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
