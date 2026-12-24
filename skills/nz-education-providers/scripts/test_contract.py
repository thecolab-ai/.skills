#!/usr/bin/env python3
"""Offline NZQA provider and missing-data checks."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests/fixtures"
PAGE = (FIXTURES / "search.html").read_text(encoding="utf-8")
DETAIL = (FIXTURES / "detail.html").read_text(encoding="utf-8")


def query(body=PAGE, args=("--name", "Example"), redirect=False):
    def fetch(url, **kwargs):
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", cli.ROOT if redirect else url
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
        return cli.run([*args, "--json"])


def detail(body=DETAIL, number="999001"):
    return query(body, ("--id", number))


def fixtures():
    page = PAGE.replace("Example School", "Wairepo – Victory")
    for term in ("Wairepo - Victory", "Wairepo—Victory", "Wairepo Victory", "Wairepo&#8211;Victory"):
        assert query(page, ("--name", term))["results"][0]["name"] == "Wairepo – Victory"
    assert query(args=("--name", "Maori"))["meta"]["total"] == 1
    page = PAGE.replace("Example School", "St Peter’s School").replace("999001", "-999001")
    assert query(page, ("--name", "St Peters"))["results"][0]["provider_id"] == "-999001"
    assert query(args=("--name", "Nobody"))["error"]["code"] == 2
    partial = query(PAGE.replace("providerId=", "broken=", 1))
    assert partial["meta"]["skipped"] == [1] and len(partial["results"]) == 1
    result = query()
    first, second = result["results"]
    assert first["name"] == "Example Māori School" and first["location"] == "Nelson"
    assert first["provider_id"] == second["provider_id"] and second["location"] is None
    assert result["meta"]["paging_complete"] and result["meta"]["total"] == 2
    assert result["meta"]["source_url"].endswith("nameQuery=")
    data = detail()
    row, = data["results"]
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == first["url"]
    assert row["organisation_number"] == "999" and row["location_number"] == "1"
    assert row["first_registered_as_shown"] == "02-06-92" and row["provider_category"] == "2"
    assert "Signatory" in row["international_student_code"]
    assert row["name"] == "Example School" and row["provider_id"] == "999001"


def hostile():
    partial = query(PAGE, ("--name", "Example", "--limit", "1"))["meta"]
    assert not partial["paging_complete"] and partial["returned"] == 1 and partial["total"] == 2
    short = DETAIL.split("<h2>Registration")[0] + "<h2>Statutory Actions</h2><div id=\"footer\"></div></html>"
    row, = detail(short.replace("999001", "9999999001"), "9999999001")["results"]
    assert row["international_student_code"] is None and row["provider_category"] is None
    assert row["first_registered_as_shown"] is None
    for bad in ("", PAGE[:-12], PAGE.replace("Location", "Address"), PAGE.replace("are 2", "are 3"),
                PAGE.replace("Organisations</p>", 'Organisations matching <b>"Else"</b></p>'), PAGE.replace("providerId=", "other=")):
        assert query(bad)["error"]["code"] == 6
    for bad in (DETAIL.replace("999001", "444"), DETAIL.replace("number</span>", "code</span>"),
                DETAIL.replace("2 <div", "7 <div"), DETAIL.replace("Code of Practice", "Code")):
        assert detail(bad)["error"]["code"] == 6
    assert query(redirect=True)["error"]["code"] == 6
    for args in (("--id", "invalid"), ("--name", " "), ("--name", "A", "--limit", "0")):
        assert query(PAGE, args)["error"]["code"] == 2
    footer = '<div id="footer"></div></html>'
    missing = ("<h1>Organisations >> NZQA - </h1><p>No provider was found with the given provider ID.</p>"
               "<h2>Statutory Actions</h2>" + footer)
    doc = detail(missing)
    assert doc["results"] == [] and doc["meta"]["total"] == 0 and "no provider under this detail ID" in doc["meta"]["note"]
    empty = "<h1>Education Organisations</h1><p>There are no providers found using those search criteria.</p>" + footer
    doc = query(empty)
    assert doc["results"] == [] and doc["meta"]["total"] == 0
    next_link = "<a rel='next' href='/providers/results.do?page=2'>2</a>"
    for reply, page in ((detail, missing), (query, empty)):
        for before, after in (("<p>", "<!--<p>"), ("<p>", "<p hidden>"), ("<p>", "<script>"),
                              ("<p>", "<p>Unable to load results. "), ("</h1>", "</h1></div>"), ("</h1>", "</h1><div>"),
                              ("</html>", next_link + "</html>"), ("</html>", "")):
            bad = page.replace(before, after, 1)
            bad += {"<!--<p>": "-->", "<script>": "</script>"}.get(after, "")
            assert reply(bad)["error"]["code"] == 6, (after, bad)
    assert detail(missing.replace("NZQA - ", "NZQA - Example School"))["error"]["code"] == 6
    assert query(PAGE.replace("</html>", next_link + "</html>"))["error"]["code"] == 6
    # A row that cannot be read might be the match, so its absence is not confirmed.
    assert query(PAGE.replace("providerId=", "broken=", 1), ("--name", "Nobody"))["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("block"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="30"), 4)):
        result = query(exc)
        assert not result["results"] and result["error"]["code"] == code
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "30"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
