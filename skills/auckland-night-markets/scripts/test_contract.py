#!/usr/bin/env python3
"""Test two-page matching and failure handling offline."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(pages, expected, *args):
    with patch.object(cli, "fetch_text", side_effect=pages) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()
        data = json.loads(output.getvalue())
        assert data["meta"]["retrieved_at"].endswith("Z") and fetch.call_count == len(pages)
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        return data


def checks():
    pages = fixture()
    loc, fees = pages
    result = check(pages, 0, "--day", "Wednesday")
    assert result["meta"]["total"] == 2 and result["meta"]["listed"] == 8
    assert result["meta"]["latest_data"] is None and result["meta"]["paging_complete"]
    assert [s["url"] for s in result["meta"]["sources"]] == [cli.LOCATIONS, cli.PRICING]
    assert [r["general_from"] for r in result["results"]] == ["FULL", "$30+"]
    assert check(pages, 0, "ONE")["results"][0]["hours"] == "5pm - late"
    check([], 2, "--day", "whenever")
    check([], 2, " ")
    check(pages, 2, "Not here")
    check(pages, 2, "one", "--day", "tuesday")
    check(['<link rel="alternate next" href="/more">' + loc], 6)
    for bad in ("", loc[:-20], loc.replace("FRIDAY", "MONDAY"), loc.replace("5pm - late", ""),
                loc.replace("</main>", '<a rel="next">Next</a></main>')):
        check([bad], 6)
    for bad in ("", fees[:-20], fees.replace("Starting from", "Total"), fees.replace("FOOD", "PRICE"),
                fees.replace("exclude GST", "include GST"),
                fees.replace("2.5m", "3m"), fees.replace("$90", "-"),
                fees.replace("</main>", "<p>Load more</p></main>")):
        check([loc, bad], 6)
    check([cli.nzfetch.Blocked("403")], 4)
    check([loc, cli.nzfetch.FetchError("timeout")], 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([loc, limited], 4)["error"]["retry_after"] == "120"


def check_individual_listings():
    loc, fees = fixture()
    for pages in [
        [loc.replace("5pm - late", "", 1), fees],
        [loc.replace("5pm - late", "unknown", 1), fees],
        [loc.replace("5pm - late", "<s>5pm - late</s>", 1), fees],
        [loc, fees.replace("$90", "$9?", 1)],
        [loc, fees.replace("<td>$90</td>", "", 1)],
        [loc, fees.replace("$90", "<s>$90</s>", 1)],
        [loc, fees.replace("$90", "\ufffd", 1)],
    ]:
        data = check(pages, 0)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and "One" in meta["skipped"][0]
        assert meta["listed"] == 8 and meta["total"] == len(data["results"]) == 7
        assert all(r["market"] != "One" for r in data["results"])
        assert check(pages, 6, "--day", "Monday")["meta"]["skipped"] == meta["skipped"]
    assert check([loc, fees.replace("FULL", "")], 0, "--day", "Wed")["results"][0]["market"] == "Four"
    conflict = check([loc, fees.replace("MONDAY", "TUESDAY")], 0)
    assert conflict["meta"]["total"] == 7 and conflict["meta"]["skipped_count"] == 2
    assert check([loc, fees.replace("Three", "Four")], 0)["meta"]["total"] == 6
    assert check([loc, fees.replace("Four", "Missing")], 0)["meta"]["total"] == 7
    duplicate = loc.replace("Four Centre", "Three Centre")
    assert check([duplicate, fees], 0)["meta"]["total"] == 6
    check([loc, fees.replace("$90", "-")], 6)
    pop = fees.replace("<table>", "<p>Promotional Stalls: $222 + GST.</p><p>Game Stalls: POA</p><table>")
    data = check([loc, pop], 0, "--day", "“Frī.”")
    assert data["results"][0]["day"] == "FRIDAY"
    assert data["meta"]["other_stall_fees"] == {"Promotional Stalls": "$222 + GST", "Game Stalls": "POA"}
    assert check([loc, fees], 0)["meta"]["other_stall_fees"] == {}
    assert check([loc, pop.replace("$222", "TBC")], 0)["meta"]["skipped"] == ["Promotional Stalls"]
    with patch.object(cli, "fetch_text", side_effect=[loc, pop.replace("FULL", "")]), \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--day", "Wed"]) == 0
        assert "Game Stalls | POA" in out.getvalue() and "Four Centre" in out.getvalue()
        assert "Skipped 1: WEDNESDAY - Three Centre" in err.getvalue()
    data = check([loc.replace("One Centre", "Ōne–Centre"), fees], 0, "One Centre")
    assert data["results"][0]["market"] == "One"


def check_empty_listing():
    import re
    loc, fees = fixture()
    def remove(n):
        return [re.sub("<li>.*?</li>", "", loc, count=n, flags=re.S),
                re.sub(r"<tr><td><div><div>[^<]+ - (?!Chartwell).*?</tr>", "", fees, count=n, flags=re.S)]
    empty = remove(0)
    data = check(empty, 0)
    assert data["results"] == [] and data["meta"]["listed"] == 0
    with patch.object(cli, "fetch_text", side_effect=empty), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "No Auckland venues listed" in out.getvalue() and cli.PRICING in out.getvalue()
    check([empty[0], fees], 6)
    monday = remove(1)
    hidden = monday[0].replace("<main>", "<!--<main>").replace("</main>", "</main>-->Unavailable")
    with patch.object(cli, "fetch_text", side_effect=[hidden, monday[1]]):
        assert cli.lookup(["--day", "Monday"]).get("error", {}).get("code") == 6
    for index in (0, 1):
        changed = monday[:index] + [monday[index].replace("</main>", "<p>Unable to load results</p></main>")]
        check(changed, 6, "--day", "Monday")
    data = check(monday, 0, "--day", "Monday")
    assert data["results"] == [] and data["meta"]["listed"] == 7
    assert "No Auckland venues listed for MONDAY" in data["meta"]["warnings"][-1]
    check([monday[0], fees], 6, "--day", "Monday")
    check([monday[0].replace("<ul>\n\n</ul>", "", 1)], 6, "--day", "Monday")
    assert check(remove(1), 0, "--day", "Tuesday")["results"]


def check_changed_listings():
    loc, fees = fixture()
    for hours in ("5pm to late", "5:30 pm – 10:00 pm"):
        changed = loc.replace("5pm - late", hours, 1)
        assert check([changed, fees], 0, "--day", "Monday")["results"][0]["hours"] == hours
    renamed = fees.replace("MONDAY - One", "MONDAY – Ōne")
    assert check([loc, renamed], 0, "One")["results"][0]["market"] == "Ōne"
    check([loc.replace("MONDAY", "<del>MONDAY</del>")], 6)
    for bad in (fees.replace("FOOD", "<s>FOOD</s>"),
                fees.replace("All prices exclude GST.", "<del>All prices exclude GST.</del>"),
                fees.replace("<table>", "<table hidden>")):
        check([loc, bad], 6)
    for bad in (fees.replace("<td>$90", '<td colspan="2">$90', 1),
                fees.replace("<td>$90</td>", "<td>$90</th>", 1)):
        assert check([loc, bad], 0)["meta"]["total"] == 7
        check([loc, bad], 6, "--day", "Mon")
    changed = fees.replace("<table>", "<p>Game Stalls – ask</p><table>")
    assert check([loc, changed], 0)["meta"]["skipped"] == ["Game Stalls"]
    duplicate = "<tr><td>MONDAY - One</td><td>$99</th><td>$40</td></tr>"
    check([loc, fees.replace("</tbody>", duplicate + "</tbody>")], 6, "--day", "Mon")


def check_redirects():
    url = cli.PRICING
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url + "/")
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.LOCATIONS)
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    check_empty_listing()
    check_individual_listings()
    check_changed_listings()
    import cli
    assert cli.normalise("Hawke’s Bāy–2026") == cli.normalise("Hawkes Bay 2026")
    assert cli.normalise(" \u200b’ ") == ""

    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["venue join", "GST", "pagination", "outages"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
