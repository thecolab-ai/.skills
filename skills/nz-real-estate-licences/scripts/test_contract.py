#!/usr/bin/env python3
"""Exercise trimmed REA pages with synthetic register fields."""
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests" / "fixtures"
COMPANY, PERSON, DETAIL = [(FIXTURES / f"{key}.html").read_text(encoding="utf-8")
                           for key in ("company", "person", "detail")]
NUMBER = ["--number", "12345678"]
BUSINESS = ["--business", "Example & Co"]
PAGE = ["--individual", "Sample", "--page", "2"]


def read(args, *pages):
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = cli.datetime(2025, 1, 13, tzinfo=cli.timezone.utc)
        replies = iter(pages)

        def fetch(url, **kwargs):
            body = next(replies)
            if isinstance(body, Exception):
                raise body
            return body.encode(), "text/html", url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch):
            return cli.run([*args, "--json"])


def fixtures():
    assert "Search page generated over a day" in read(BUSINESS, COMPANY.replace("2025", "2022"))["meta"]["notice"]
    assert "Detail page generated over a day" in read(NUMBER, COMPANY, DETAIL.replace("01/13/2025", "01/13/2022"))["meta"]["notice"]
    data = read(BUSINESS, COMPANY)
    assert data["meta"]["source_url"].endswith("org=Example+%26+Co")
    assert data["meta"]["paging_complete"] and data["meta"]["retrieved_at"].endswith("Z")
    assert data["results"][0]["business"] == "Example & Co"
    detail = read(NUMBER, COMPANY, DETAIL)
    row = detail["results"][0]
    assert row["url"] == detail["meta"]["detail_url"]
    assert row["expiry"] == "31/01/2025" and row["licence_class"] == "Agent"
    data = read(PAGE, PERSON)
    assert data["meta"]["total"] == 26 and not data["meta"]["paging_complete"]
    assert data["meta"]["page"] == 2 and data["meta"]["returned"] == 1
    assert data["results"][0]["status"] == "Active Pending Renewal"
    assert data["results"][0]["preferred_name"] is None
    two_office = (
        PERSON.replace("26 found", "2 found")
        .replace("Active Pending Renewal", "Active")
        .replace(
            "</tr></tbody>",
            '</tr><tr><td><a href="licence?licenceid=00000000-0000-0000-0000-000000000001&empid=00000000-0000-0000-0000-000000000002">Sample</a></td>'
            "<td></td><td>Second Office Ltd</td><td>Epsom</td><td>Example Town</td><td>Active</td></tr></tbody>",
        )
        .replace('class="pagination"', 'class="none"')
    )
    ind_detail = DETAIL.replace("Company", "Individual")
    multi = read(NUMBER, two_office, ind_detail)
    assert "error" not in multi and multi["meta"]["returned"] == 2 and multi["meta"]["total"] == 2
    assert [r["business"] for r in multi["results"]] == ["Example & Co", "Second Office Ltd"]
    assert all(r["number"] == "12345678" and r["licence_type"] == "Individual" and r["expiry"] == "31/01/2025"
               for r in multi["results"])
    inconsistent = two_office.replace("Active", "Suspended", 1)
    checked = read(NUMBER, inconsistent, ind_detail)
    assert checked["meta"]["skipped_count"] == 1 and checked["meta"]["returned"] == 1
    assert "Example & Co" in checked["meta"]["skipped"][0] and checked["meta"]["partial"]
    assert checked["results"][0]["business"] == "Second Office Ltd"
    assert read(NUMBER, two_office.replace("Active", "Suspended"), ind_detail)["error"]["code"] == 6
    ambig = two_office.replace(
        "licenceid=00000000-0000-0000-0000-000000000001&empid=00000000-0000-0000-0000-000000000002",
        "licenceid=00000000-0000-0000-0000-000000000002&empid=00000000-0000-0000-0000-000000000002",
    )
    assert read(NUMBER, ambig)["error"]["code"] == 2


def spellings():
    assert set(cli.name_variants("Hawke’s–Bay")) == {
        "Hawke’s–Bay", "Hawke's-Bay", "Hawke’s-Bay", "Hawke's Bay", "Hawke’s Bay"}
    assert cli.name_variants("Waikato\u00a0Realty") == ["Waikato Realty"]
    assert cli.name_variants(" Real Estate - ") == ["Real Estate -"]
    assert "Real Estate - East" in cli.name_variants("Real Estate - East")
    literal = read(["--business", "Real Estate -"], COMPANY)
    assert literal["meta"]["source_url"].endswith("org=Real+Estate+-")
    assert len(literal["results"]) == 1
    empty = (FIXTURES / "empty.html").read_text().replace("12/26/2026", "01/13/2025")
    second = COMPANY.replace("000000000001", "000000000002").replace("Example &amp; Co", "Example East")
    args = ["--business", "“Hawke’s Bay”"]
    combined = read(args, COMPANY, second)
    meta = combined["meta"]
    assert meta["returned"] == meta["total"] == 2
    assert [r["business"] for r in combined["results"]] == ["Example & Co", "Example East"]
    first, last = meta["searches"]
    assert first["source_url"].endswith("org=Hawke%27s+Bay")
    assert last["source_url"].endswith("org=Hawke%E2%80%99s+Bay")
    overlap = read(args, COMPANY, COMPANY)
    assert overlap["meta"]["total"] == 2 and overlap["meta"]["returned"] == 1
    assert read(args, COMPANY, COMPANY.replace("Active", "Suspended"))["error"]["code"] == 6
    assert read(args, COMPANY, "maintenance")["error"]["code"] == 6
    assert read(args, empty, empty)["results"] == []
    data = read(["--business", "Wa\u0304i–Test"], empty, empty, COMPANY)
    assert data["meta"]["source_url"].endswith("org=W%C4%81i+Test")
    assert data["meta"]["searches"][0]["source_url"].endswith("org=W%C4%81i%E2%80%93Test")
    assert data["meta"]["searches"][1]["source_url"].endswith("org=W%C4%81i-Test")
    assert data["results"] and "No entries" not in data["meta"]["notice"]
    assert read(PAGE, PERSON.replace("ind=Sample", "ind=Other"))["error"]["code"] == 6
    page_args = ["--individual", "Sam–ple", "--page", "2"]
    data = read(page_args, empty, empty, PERSON.replace("ind=Sample", "ind=Sam+ple"))
    assert data["meta"]["returned"] == 1 and data["meta"]["page"] == 2
    assert read(page_args, empty, empty, empty)["error"]["code"] == 2


def partial_and_details():
    from contextlib import redirect_stdout, redirect_stderr
    from io import StringIO

    extra = COMPANY.split("<tbody>")[1].split("</tbody>")[0].replace("Example &amp; Co", "Other Ltd")
    conflict = COMPANY.replace("1 found", "2 found").replace(
        "</tbody>", extra.replace("Other Ltd", "Example &amp; Co").replace("Active", "Suspended") + "</tbody>")
    assert read(BUSINESS, conflict).get("error", {}).get("code") == 6
    ambiguous = COMPANY.replace("1 found", "2 found").replace(
        "</tbody>", extra.replace("000000000001", "000000000002").replace("Active", "") + "</tbody>")
    assert read(NUMBER, ambiguous, DETAIL).get("error", {}).get("code") == 6
    same = ambiguous.replace("000000000002", "000000000001")
    verified = read(NUMBER, same, DETAIL)
    assert verified["meta"]["partial"] and verified["results"][0]["number"] == "12345678"
    renamed = COMPANY.replace("1 found", "2 found").replace("</tbody>", extra + "</tbody>")
    assert read(BUSINESS, renamed)["error"]["code"] == 6
    duplicate = read(BUSINESS, renamed.replace("Other Ltd", "Example &amp; Co"))
    assert duplicate["meta"]["skipped_count"] == 1 and duplicate["meta"]["returned"] == 1
    for bad in (extra.replace("Active", ""), extra.replace("licence?", "missing?")):
        mixed = COMPANY.replace("1 found", "2 found").replace("</tbody>", bad + "</tbody>")
        data = read(BUSINESS, mixed)
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["meta"]["skipped"] == ["row 2 (Other Ltd)"]
        assert data["meta"]["total"] == 2 and data["meta"]["returned"] == 1
        assert data["results"][0]["business"] == "Example & Co"
    url = data["meta"]["source_url"]
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(mixed.encode(), "", url)), \
            redirect_stdout(StringIO()), redirect_stderr(StringIO()) as err:
        assert cli.main(BUSINESS) == 0
        assert "Skipped 1 row 2 (Other Ltd)" in err.getvalue()

    fields = [("Trading name/s", "One &amp; Co"), ("Franchise group", "Sample Group"),
              ("Type of Real Estate work", "Residential Sales, Rural Sales"), ("Phone", "omitted")]
    details = "".join(f'<div class="col-md-4 fw-semibold">{k}</div><div class="col-md-8">{v}</div>'
                      for k, v in fields) + DETAIL
    row, = read(NUMBER, COMPANY, details)["results"]
    assert row["trading_names"] == "One & Co" and row["franchise_group"] == "Sample Group"
    assert row["work_type"] == "Residential Sales, Rural Sales" and "omitted" not in row.values()


def hostile():
    for args in ([], ["--number", "abc"], ["--number", "12"], ["--business", " "], ["--business", "ab"],
                 ["--individual", "Wu"], [*NUMBER, "--page", "2"], [*PAGE, "--extra"]):
        assert read(args)["error"]["code"] == 2
    too_short = '<div id="searchResult">Please enter at least 3 characters for search.</div><div id="searchFAQs"><!-- Generated at 01/13/2025 10:51:19 AM --></html>'
    assert read(BUSINESS, too_short)["error"]["code"] == 2
    assert read(BUSINESS, COMPANY.replace("1 found", "0 found"))["error"]["code"] == 6
    missing = COMPANY.replace("<table", "No matches were found for the search criteria entered.<table")
    assert read(BUSINESS, missing)["error"]["code"] == 6
    for bad in ("", COMPANY[:-12], COMPANY.replace("Status", "Type"),
                COMPANY.replace("1 found", "2 found"), COMPANY.replace('href="', 'href="//example.com/')):
        assert read(BUSINESS, bad)["error"]["code"] == 6
    assert read(PAGE[:-2], PERSON)["error"]["code"] == 6
    assert read(PAGE, COMPANY)["error"]["code"] == 2
    for bad in (DETAIL.replace("12345678", "12345679"), DETAIL.replace("Active", "Suspended"),
                DETAIL.replace("Expiry date", "Expire"), DETAIL[:-12]):
        data = read(NUMBER, COMPANY, bad)
        assert data["results"] == [] and data["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.Blocked("blocked"), 4), (cli.nzfetch.FetchError("timeout"), 5),
                      (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        result = read(NUMBER, COMPANY, exc)
        assert result["error"]["code"] == code and not result["results"]
        if isinstance(exc, cli.nzfetch.RateLimited):
            assert result["error"]["retry_after"] == "45"


def check_empty():
    import json
    from contextlib import redirect_stdout
    import io
    empty = (FIXTURES / "empty.html").read_text()
    url = cli.ROOT + "?searchOption=1&lic=12345678"
    for flags in (["--json"], []):
        args = [*NUMBER, *flags]
        out = io.StringIO()
        with (patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(empty.encode(), "text/html", url)]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No entries listed" in text
    for final in (cli.ROOT, url.replace("/?", "/other?"), url.replace("12345678", "12345679")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", final)):
            assert cli.run(NUMBER)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (empty.encode(), "", url)):
        assert cli.run(PAGE)["error"]["code"] == 2
    for bad in (empty.replace("alert-warning", "alert-error"), empty.replace("</p>", " Maintenance</p>")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(bad.encode(), "", url)):
            assert cli.run(NUMBER)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    fixtures()
    spellings()
    partial_and_details()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
