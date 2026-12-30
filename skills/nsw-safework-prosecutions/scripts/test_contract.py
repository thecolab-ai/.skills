#!/usr/bin/env python3
"""Exercise SafeWork NSW summaries without a network connection."""
from datetime import date
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
P = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = ('<html><meta name="DCTERMS.modified" content="2026-12-08" />'
        '<h2>Prosecution summaries</h2><p>Our summaries are updated every three months.</p>'
        '<div id="component_1521987">&nbsp; &nbsp;</div>' + P["first"] + P["second"]
        + "<!-- Asset Contents End --></html>")


def run(*args, page=PAGE):
    with patch.object(cli, "read_page", side_effect=[page]) as fetch:
        data = cli.run([*args, "--json"], date(2026, 12, 24))
        if fetch.called:
            assert fetch.call_args.kwargs["allowed_hosts"] == {"www.safework.nsw.gov.au"}
        return data


def fixtures():
    check_searches()
    data = run("--search", "INDUSTRIAL court", "--year", "2026")
    row, = data["results"]
    assert row["heading_date"] == "2026-08-28" and row["paragraphs"][-1].endswith("$30,000.")
    assert data["meta"]["latest_data"] == "2026-12-08" and not data["meta"]["partial"]
    assert data["meta"]["total"] == 1 and data["meta"]["readable"] == 2
    print("[PASS] fixture case dates and body search")

    first = run("--limit", "1")
    assert first["meta"]["next_offset"] == 1 and first["meta"]["total"] == 2
    last = run("--offset", "1", page=PAGE.replace("component_1536178", "content_container_1536178")
               .replace("25 August 2026</h3>", "<strong>5 August&nbsp;2026</strong></h3>"))
    second, = last["results"]
    assert last["meta"]["paging_finished"] and " & " in second["heading"]
    assert second["heading_date"] == "2026-08-05" and "25 August 2026" in second["paragraphs"][-1]
    assert "$800,000" in second["paragraphs"][-1]
    print("[PASS] fixture older layout, different dates and paging")

    for bad in (PAGE.replace("25 August", "35 August"), PAGE.replace("was fined", "paid").replace(
            "was convicted by the District", "appeared in the District"), PAGE.replace("</p></div>", "</div>", 1)):
        partial = run(page=bad)
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert run("--search", "absent", page=bad)["error"]["code"] == 6
    print("[PASS] fixture unreadable summaries isolated")

    for args in (["--year", "1999"], ["--year", "2023"], ["--search", "  "], ["--search", "absent"],
                 ["--limit", "0"], ["--offset", "2"], ["--offset", "-1"]):
        assert run(*args)["error"]["code"] == 2
    assert "Old quarterly" in cli.parse(PAGE, date(2027, 6, 1))[1]["note"]
    assert "Old quarterly" in run(page=PAGE.replace("2026</h3>", "2024</h3>"))["meta"]["note"]
    for old, new in (("2026-12-08", "2026-08-01"), ("2026-12-08", "2026-12-30"),
                     ("</html>", ""), ("component_1536178", "component_1536176"),
                     ("<h3>", "<h4>"), ("<!-- Asset", "<!-- Other")):
        assert run(page=PAGE.replace(old, new))["error"]["code"] == 6, old
    assert run(page="")["error"]["code"] == 6
    print("[PASS] fixture absent matches, changed and stale source")

    assert run(page=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(page=cli.nzfetch.FetchError("offline"))["error"]["code"] == 5
    error = run(page=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture blocked, offline and limited")


def check_searches():
    # A symbol alone must not match the word "and" in unrelated outcomes.
    literal, = run("--search", "&")["results"]
    assert literal["anchor"] == "component_1536178"
    assert run("--search", "& fined")["error"]["code"] == 2
    for query in ("‘ĀNJ Container–Services and Bond Stores’", "Services&Bond"):
        row, = run("--search", query)["results"]
        assert "Services & Bond" in row["heading"]
        assert row["case_url"] == cli.URL + "#component_1536178"
    spelled = PAGE.replace("Services &amp; Bond", "Services and Bond")
    assert run("--search", "Services & Bond", page=spelled)["meta"]["total"] == 1
    different = PAGE.replace("28 August 2026</h3>", "05 August 2026</h3>")
    for query in ("5 August 2026", "05 August 2026", "28 August 2026"):
        case, = run("--search", query, page=different)["results"]
        assert case["heading_date"] == "2026-08-05" and "28 August" in case["paragraphs"][-1]
    assert run("--search", "5 August 2026")["error"]["code"] == 2
    for bad in ("\ufffd", "&#xfffd;", '<span hidden>Prolec</span>', '<span style="display:none">Prolec</span>'):
        damaged = PAGE.replace("Prolec", bad, 1)
        partial = run(page=damaged)
        assert partial["meta"]["skipped"] == ["component_1536176"]
        assert partial["results"][0]["anchor"] == "component_1536178"
        assert run("--search", "Prolec", page=damaged)["error"]["code"] == 6
    assert run(page=PAGE.replace("</html>", "\ufffd</html>"))["error"]["code"] == 6
    assert run(page=PAGE.replace("</html>", "<a REL = next>more</a></html>"))["error"]["code"] == 6
    assert run(page=PAGE.replace("</html>", '<a rel="nofollow next">more</a></html>'))["error"]["code"] == 6
    with patch.object(cli, "run", return_value=partial), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert cli.URL + "#component_1536178" in out.getvalue()
    miss = run("--search", "Prolec", page=damaged)
    with patch.object(cli, "run", return_value=miss), redirect_stderr(io.StringIO()) as err:
        assert cli.main([]) == 6
    assert "Skipped 1 component_1536176" in err.getvalue()
    print("[PASS] fixture company names, full dates, links and damaged cases")


# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    empty = PAGE.replace(P["first"], "").replace(P["second"], "")
    hidden = PAGE.replace(P["first"], "<!--" + P["first"] + "-->")
    assert run(page=hidden)["meta"]["readable"] == 1
    assert run("--offset", "1", page=empty)["error"]["code"] == 6
    for bad in (empty, PAGE.replace("component_", "card_"), empty.replace("<!-- Asset", "Unavailable<!-- Asset"),
                empty.replace("<!-- Asset", "<a rel='next'>Next</a><!-- Asset")):
        assert run(page=bad)["error"]["code"] == 6


def check_redirects():
    url = cli.URL
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url.rstrip("/") + "/#top")
        assert cli.read_page(url) == "page"
        fetch.return_value = (b"page", "text/html", url + "/other")
        with TestCase().assertRaisesRegex(ValueError, "redirect"):
            cli.read_page(url)


if __name__ == "__main__":
    check_redirects()
    check_empty()
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
