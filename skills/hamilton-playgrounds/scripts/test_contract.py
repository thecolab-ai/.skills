#!/usr/bin/env python3
"""Check facility selection and paging with no network calls."""
import re
from unittest.mock import patch

import cli
from smoke_test import PAGE, ROOT, fixtures
from contract_test import run_contract_test

ARGS = ["--facility", "1", "--page", "2"]


def check(code, args=ARGS, page=PAGE):
    with patch.object(cli, "fetch_page", side_effect=[page]):
        data = cli.run([*args, "--json"])
    assert data["meta"]["retrieved_at"].endswith("Z")
    assert data.get("error", {}).get("code", 0) == code, data
    if code:
        assert data["results"] == []
    return data


def checks():
    fixtures()
    listing = check(0, ["--facilities"], PAGE.replace("checked", "", 1))
    assert listing["results"][1]["id"] == "2"
    assert listing["meta"]["all_results_returned"]
    meta = check(0)["meta"]
    assert meta["paging_complete"] and not meta["all_results_returned"]
    assert meta["returned"] == 2 and meta["total"] == 12 and meta["next_page"] is None
    assert meta["latest_data"] is None and meta["source_url"].endswith("=1&start=10")
    card = re.search("<li>.*?</li>", PAGE, re.S)[0]
    singular = PAGE.replace("11-12 of 12 results", "1 result")
    single = singular.replace(card, "")
    result = check(0, ARGS[:2], single)
    assert result["meta"]["total"] == 1 and result["meta"]["all_results_returned"]
    assert result["meta"]["next_page"] is None and result["results"][0]["suburb"] == "South"
    check(6, ARGS, single)
    check(6, ARGS[:2], singular)
    check(6, ARGS[:2], single.replace("1 result", "1 result</p><p>Showing 1-1 of 1 results"))
    extra = "".join(card.replace("/test/", f"/test-{i}/") for i in range(8))
    link = '<a class="next" href="/community-spaces/playgrounds?facility%5B0%5D=1&amp;start=10">Next</a>'
    check(6, ARGS[:2], single.replace("</ul>", "</ul>" + link))
    first = PAGE.replace("11-12", "1-10").replace("</ul>", extra + "</ul>" + link)
    assert check(0, ARGS[:2], first)["meta"]["next_page"] == 2
    radio = ('<input id="suburb-8" name="suburb" type="radio" value="8" checked />'
             '<label for="suburb-8">North</label>')
    local = first.replace('value="" checked />', 'value="" />' + radio)
    check(6, ["--facility", "1", "--suburb", "8"], local)
    local = local.replace("amp;start=10", "amp;suburb=8&amp;start=10")
    assert check(0, ["--facility", "1", "--suburb", "8"], local)["meta"]["next_page"] == 2
    partial = check(0, ARGS[:2], first.replace("/test/", "/example/"))
    assert partial["meta"]["skipped_count"] == 2 and partial["meta"]["returned"] == 8
    orphan = '<a href="/community-spaces/playgrounds/detail/lost/">Lost</a>'
    check(6, page=PAGE.replace("</ul>", orphan + "</ul>"))
    check(6, ARGS[:2], first.replace(link, ""))
    check(6, ARGS[:2], first.replace("start=10", "start=1"))
    for args in ([], ["--facility", "3"], ["--facility", "-1"], ["--facilities", "--page", "2"],
                 ["--facility", " ’ "], [*ARGS[:2], "--page", "0"]):
        check(2, args)
    check(6, ARGS[:2])
    for old, new in (("11-12", "11-11"), ("of 12", "of 13"), ("checked", ""),
                     ("value=\"2\"", "value=\"3\""), ("</html>", ""),
                     ("</li>", ""), ("/test/", "/example/"),
                     ("</ul>", "</ul>" + link)):
        check(6, page=PAGE.replace(old, new, 1))
    check(6, page="")
    check(4, page=cli.nzfetch.Blocked("403"))
    assert check(4, page=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"
    check(5, page=cli.nzfetch.FetchError("timeout"))


def check_suburbs():
    control = ('<input id="suburb-8" name="suburb" type="radio" value="8" checked />'
               '<label for="suburb-8">Nōrth</label>')
    combined = PAGE.replace('value="" checked />', 'value="" />' + control)
    combined = combined.replace("</h3>", "</h3><p>Grass &amp; trees</p>", 1)
    index = combined.replace("checked", "").replace('value="" />', 'value="" checked />')
    assert check(0, ["--suburbs"], index)["results"] == [dict(id="8", suburb="Nōrth")]
    only = combined.replace("checked", "", 1)
    local = check(0, ["--suburb", "8", "--page", "2"], only)
    assert local["meta"]["suburb"] == "Nōrth"
    assert local["meta"]["skipped"] == ["Other"] and local["meta"]["returned"] == 1
    wrapped = combined.replace("Grass &amp; trees", "Grass<br />\r\n<br />&amp; trees")
    assert check(0, [*ARGS, "--suburb", "8"], wrapped)["results"][0]["description"] == "Grass & trees"
    check(6, [*ARGS, "--suburb", "8"], combined.replace(" North</p>", " South</p>"))
    check(6, [*ARGS, "--suburb", "8"], PAGE)
    check(6, [*ARGS, "--suburb", "8"], combined.replace("suburb-8", "suburb-7"))
    check(6, ["--suburbs"], index.replace('for="suburb-8"', 'for="suburb-9"'))
    check(2, ["--facility", "bad"], index)
    check(2, ["--suburbs", "--facility", "1"], index)
    with patch.object(cli, "fetch_page", side_effect=[index, combined]) as fetch, patch.object(cli.time, "sleep") as pause:
        data = cli.run(["--facility", "“Tēst–play”", "--suburb", "north", "--page", "2"])
        pause.assert_called_once_with(5)
        assert fetch.call_args.args == (cli.URL + "?facility%5B%5D=1&suburb=8&start=10",)
        assert data["meta"]["facility_id"] == "1" and data["meta"]["suburb_id"] == "8"
        assert data["results"][0]["description"] == "Grass & trees"
    with patch.object(cli, "fetch_page", side_effect=[index, combined.replace("Test play", "Other")]), patch.object(cli.time, "sleep"):
        assert "error" in cli.run(["--facility", "Test play", "--suburb", "8", "--page", "2"])
    for old, new, name in (("South", " ", "Other"), ("<h3>Other", "<h3>Wrong", "Wrong"),
                           ("Suburb:", "Area:", "A & B"), ("/test/", "/bad!/", "A & B")):
        data = check(0, page=PAGE.replace(old, new, 1))
        m = data["meta"]
        assert m["partial"] and m["skipped"] == [name] and m["skipped_count"] == 1
        assert m["returned"] == 1 and m["total"] == 12 and not m["all_results_returned"]


def check_empty():
    import json
    from contextlib import redirect_stdout
    import io
    blank = (ROOT / "tests/fixtures/empty.html").read_text()
    query = ["--facility", "215"]
    for flags in (["--json"], []):
        args = query + flags
        out = io.StringIO()
        with (patch.object(cli, "fetch_page", side_effect=[blank]),
              redirect_stdout(out)):
            assert cli.main(args) == 0, out.getvalue()
        text = out.getvalue()
        if flags:
            data = json.loads(text)
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "No playgrounds listed" in text
    check(2, query + ["--page", "2"], blank)
    extra = '<input id="suburb-1" name="suburb" type="radio" value="1" checked />'
    check(6, query, blank.replace("</main>", extra + "</main>"))
    for bad in (blank.replace("checked", "", 1), blank.replace("No results", "Unavailable"),
                blank.replace("<main", "Under maintenance<main"),
                "<a rel='next'>" + blank, blank.replace("</main>", '<ul class="card-grid"></ul></main>')):
        check(6, query, bad)
    check(6, ARGS[:2], re.sub("<li>.*?</li>", "", PAGE, flags=re.S).replace("11-12 of 12 results", "0 results"))


def check_redirects():
    from unittest import TestCase
    url = cli.URL + "?facility%5B%5D=204&start=10"
    equivalent = cli.URL + "/?start=10&facility%5B0%5D=204"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch_page(url) == "page"
    for target in (cli.URL, url.split("&")[0], url.replace("204", "215")):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


if __name__ == "__main__":
    check_redirects()
    check_suburbs()
    check_empty()
    checks()
    raise SystemExit(run_contract_test(ROOT))
