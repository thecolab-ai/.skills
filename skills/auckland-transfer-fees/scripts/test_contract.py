#!/usr/bin/env python3
"""Check fee bands, conditions, stale dates and incomplete schedule handling."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli, "fetch_text", side_effect=[page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (page is not None)
        return data


def checks():
    page = fixture()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        url = cli.ROOT + "/patiki-road-resource-recovery-centre"
        fetch.return_value = (page.encode(), "text/html", url + "/?filter=resource-recovery-centre")
        assert cli.lookup(["patiki"])["meta"]["listed"] == 13
        fetch.return_value = (page.encode(), "text/html", url)
        assert cli.lookup(["patiki"])["error"]["code"] == 6
    check(None, 2, "absent")
    check(None, 2, "patiki", " ")
    check(page, 2, "patiki", "Absent")
    check(page, 6, "wiri")
    data = check(page, 0, "patiki")
    meta = data["meta"]
    assert meta["listed"] == meta["total"] == 13 and meta["paging_complete"]
    assert meta["latest_data"] == "2020-05-01" and "over a year" in meta["warning"]
    assert meta["exclusions"][0] == "Example not allowed"
    assert data["results"][-2]["price"] == "$10.00 each (Max of 3 items)"
    assert data["results"][-1]["minimum_note"] is None
    assert data["results"][9]["minimum_note"] == "Minimum $15 up to 15 kg"
    assert data["results"][8]["minimum_note"] == "no minimum"
    green = check(page, 0, "PATIKI", "green")
    assert green["meta"]["total"] == 4 and green["results"][0]["price"] == "$1.25"
    assert green["meta"]["notes"] == meta["notes"]
    assert check(page, 0, "Pātiki", "grēen")["results"] == green["results"]
    for alias in ("greenwaste", "‘green–wāste’"):
        assert check(page, 0, "Pātiki–Road", alias)["results"] == green["results"]
    assert cli.station("Constellation Drive") == "constellation"
    addressed = page.replace(r'\"siteName\"', r'\"address\":\"12 Test Road\",\"siteName\"')
    assert check(addressed, 0, "patiki")["meta"]["address"] == "12 Test Road"
    with patch.object(cli, "fetch_text", return_value=addressed.replace("1.25", "1..25")):
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["patiki", "green"]) == 0
        assert "Skipped 1" in out.getvalue() and "12 Test Road" in out.getvalue()
    for before, after, label in (("$$1.00", "$1.00", "Refuse"), ("1.25", "1..25", "Green"),
                                 ("1,000.00", "1,0", "Example B"), ("no minimum", "", "Example A")):
        bad = page.replace(before, after, 1)
        result = check(bad, 0, "patiki")
        info = result["meta"]
        assert info["listed"] == 13 and info["total"] == len(result["results"]) == 12
        assert info["partial"] and info["skipped_count"] == 1 and label in info["skipped"][0]["item"]
        check(bad, 6, "patiki", "absent")
        if label.startswith("Example"):
            check(bad, 6, "patiki", label)
    for before, after in (("0 - 20kg", "21 - 30kg"), ("Example A", "Example B")):
        result = check(page.replace(before, after, 1), 0, "patiki")
        assert result["meta"]["skipped_count"] == 2 and result["meta"]["total"] == 11
        assert all(after in (r["band"] or r["item"]) for r in result["meta"]["skipped"])
    accented = page.replace("Patiki Example", "Pātiki Example")
    for bad in (page.replace("0 - 20kg", "21 - 30kg", 1).replace("$$1.00", "$$bad"),
                page.replace("Example A", "Example B").replace("no minimum", ""),
                page.replace("Example A", "EXAMPLE B"),
                page.replace("0 - 20kg", "21–30kg", 1)):
        meta = check(bad, 0, "patiki")["meta"]
        assert meta["listed"] == 13 and meta["skipped_count"] == 2 and meta["total"] == 11
        assert sorted(row["row"] for row in meta["skipped"]) == [1, 2]
    for label in ("unknown kg", "30 - 10kg"):
        assert check(page.replace("0 - 20kg", label, 1), 0, "patiki")["meta"]["skipped_count"] == 1
    check(page.replace("no minimum", "Min \\ufffd"), 6, "patiki", "Example A")
    check(page.replace("</html>", "<link rel = next href='?page=2'></html>"), 6, "patiki")
    assert check(page.replace("0 - 20kg", "Up to 20kg"), 0, "patiki")["meta"]["total"] == 13
    assert check(accented, 0, "patiki")["meta"]["station"] == "Pātiki Example"
    check("<!--" + page + "--></html>", 6, "patiki")
    check(page.replace("pricePerTonne", "unknown"), 6, "patiki")
    check(page.replace("weightToAndFrom", "unknown"), 6, "patiki")
    for before, after in (("2020", "2999"), ("2020", "2010"), ("pricingLines", "rates"),
                          ("addNotes", "missing"), ("GST inclusive", "unknown"),
                          ("exclusions 1", ""), ("__next_f", "__unknown")):
        assert before in page
        check(page.replace(before, after, 1), 6, "patiki")
    for bad in ("", page[:-10], page + page, page.replace("</html>", '<a rel="next">Next</a></html>')):
        check(bad, 6, "patiki")
    check(cli.nzfetch.Blocked("403"), 4, "patiki")
    check(cli.nzfetch.FetchError("timeout"), 5, "patiki")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check(limited, 4, "patiki")["error"]["retry_after"] == "120"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["fees", "exclusions", "coverage", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
