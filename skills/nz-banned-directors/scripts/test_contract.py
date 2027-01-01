#!/usr/bin/env python3
"""Offline tests with de-identified Companies Office markup."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PAGE = (SKILL / "tests/fixtures/listing.html").read_text(encoding="utf-8")
NOW = datetime.fromisoformat("2026-12-23T13:13:24+00:00")


def run(body=PAGE, *args, name="Example", now=NOW, final=None):
    def response(url, **kwargs):
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response) as fetch, \
            patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = now
        result = cli.run([name, "--json", *args])
        if "--page" in args and args[-1] == "2":
            assert "start=25&limit=25" in fetch.call_args.args[0]
        return result


def fixtures():
    # Literal quotes can change the register's result set.
    for quote, encoded in (('"', "%22"), ("'", "%27")):
        query = quote + "Example" + quote
        echoed = query.replace('"', "&quot;")
        quoted = run(PAGE.replace('value="Example"', f'value="{echoed}"'), name=query)
        assert f"q={encoded}Example{encoded}&" in quoted["meta"]["source_url"]
        assert quoted["meta"]["total"] == 2
        assert run(PAGE, name=query)["error"]["code"] == 6
    result = run()
    info = result["meta"]
    assert info["paging_complete"] and info["total"] == info["returned"] == 2
    assert info["report_generated_at"] == "2026-12-24T02:13:23+13:00"
    assert "roleType=DDIR" in info["source_url"] and info["retrieved_at"].endswith("Z")
    first, second = result["results"]
    assert first["aliases_listed"] and first["listed_name"] == "EXAMPLE, Sample"
    assert first["disqualified_criteria"].startswith("Section 385") and first["start_date"] == "2025-02-01"
    assert second["disqualified_criteria"] is None and second["comment_listed"]
    assert second["end_date"] == "2031-08-12" and "REDACTED" not in str(result)


def partial():
    for damaged, position in ((PAGE.replace("01 Feb 2029", "01 Feb 2021"), 1),
                              (PAGE.replace("12 Aug 2031", "unknown"), 2),
                              (PAGE.replace("TEST, Example", ""), 2)):
        result = run(damaged)
        info = result["meta"]
        assert info["skipped_count"] == 1 and info["skipped"] == [position]
        assert info["partial"] and not info["paging_complete"] and info["returned"] == 1
        assert info["total"] == 2 and info["next_page"] is None and "REDACTED" not in str(result)
        assert result["results"][0]["position"] == 3 - position
    # A bad last row on page one must not change the page offset.
    first, _ = PAGE.split("<tbody>")[1].split("</tbody>")[0].split("<tr>")[1:]
    body = PAGE.replace("<tr>" + first, ("<tr>" + first) * 24)
    body = body.replace("1 - 2 of 2", "1 - 25 of 26").replace("12 Aug 2031", "bad")
    body = body.replace("<tbody>", '<span class="current">1</span>' * 2 + "<tbody>")
    assert run(body)["meta"]["next_page"] == 2


def hostile():
    for marker in ("<div class='noResultMessage1'></div>", '<div class="extra noResultMessage1"></div>'):
        assert run(PAGE.replace("</html>", marker + "</html>")).get("error", {}).get("code") == 6
    page2 = PAGE.replace("1 - 2 of 2", "26 - 27 of 27").replace(
        "<tbody>", '<span class="current">2</span>' * 2 + "<tbody>")
    result = run(page2, "--page", "2")
    assert result["results"][0]["position"] == 26 and result["meta"]["next_page"] is None
    assert not result["meta"]["paging_complete"]
    assert "over an hour" in run(PAGE.replace("26 02:", "26 00:"))["meta"]["caution"]
    for bad in ("", PAGE[:-10], page2, PAGE.replace("DDIR", "DIR"), PAGE.replace('value="Example"', 'value="No"'),
                PAGE.replace("Start date:", "Date:"),
                PAGE.replace("NZDT", "NZST"), PAGE.replace("2 of 2", "3 of 3"), PAGE.replace("(Disqualified)", ""),
                PAGE.replace("Disqualified criteria:", "Notes:"), PAGE.replace("02:13", "02:43")):
        result = run(bad)
        assert not result["results"] and result["error"]["code"] == 6
    empty = (SKILL / "tests/fixtures/empty.html").read_text()
    options = dict(name="Zzxqnonexistent", now=datetime.fromisoformat("2026-12-26T18:35:00+00:00"))
    data = run(empty, **options)
    assert data["results"] == [] and data["meta"]["total"] == 0
    wrapped = empty.replace("<html>", '<html><div class="panelTabs results">').replace("</html>", "</div></html>")
    assert run(wrapped, **options)["meta"]["total"] == 0
    assert data["meta"]["next_page"] is None and "No matching listings" in data["meta"]["caution"]
    url = data["meta"]["source_url"]
    assert run(empty, final=url.replace("search?", "search/?"), **options)["meta"]["total"] == 0
    for final in (cli.SEARCH, url.replace("DDIR", "DIR"), url.replace("Zzxqnonexistent", "other")):
        assert run(empty, final=final, **options)["error"]["code"] == 6
    for bad in (empty.replace("noResultMessage1", "other"), empty.replace("exact search", "query"),
                empty.replace("</html>", '<h4>Displaying 1 - 2 of 2 results.</h4></html>')):
        assert run(bad, **options)["error"]["code"] == 6
    assert run(empty, "--page", "2", **options)["error"]["code"] == 6
    for conflicting in ("<table class='results'><tr><td>Listing</td></tr></table>",
                        "<a rel='next' href='?start=25'>Next</a>", '<div class="indResult extra"></div>'):
        assert run(empty.replace("</html>", conflicting + "</html>"), **options).get("error", {}).get("code") == 6
    assert run(empty.replace("Zzxqnonexistent", "Mārie"), **dict(options, name="Mārie"))["meta"]["total"] == 0
    normal = "Mārie-Anne O'Connor"
    original = "“Ma\u0304rie–Anne O’Connor”"
    body = empty.replace("Zzxqnonexistent", normal)
    data = run(body, name=original, now=options["now"])
    assert "q=M%C4%81rie-Anne+O%27Connor" in data["meta"]["source_url"]
    assert normal in data["meta"]["caution"] and data["meta"]["total"] == 0
    assert run(body.replace("Mārie", "Marie"), name=original, now=options["now"])["error"]["code"] == 6
    assert run(PAGE, "--page", "2")["error"]["code"] == 2
    assert run(PAGE, "--page", "0")["error"]["code"] == 2
    assert cli.run(["*"])["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("block"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="30"), 4)):
        result = run(exc)
        assert result["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "30"


if __name__ == "__main__":
    fixtures()
    partial()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
