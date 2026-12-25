#!/usr/bin/env python3
"""Check page selection, dates and address handling."""
import json
from pathlib import Path
from unittest.mock import patch

import cli


def check_fixtures():
    html = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())["html"]
    args = ["--origin=-23.38,150.51", "--page", "2"]
    with patch.object(cli.nzfetch, "fetch_text", return_value=html) as fetch:
        data = cli.run(args)
        row, = data["results"]
        assert row["visit_text"] == "Mobile van site: Next due May 2028"
        assert row["address_lines"] == ["Sample Hall", "Example QLD 4000"]
        assert row["url"].endswith("sample%20site")
        assert data["meta"]["paging_finished"] and data["meta"]["total"] == 11
        assert data["meta"]["latest_data"] is None
        assert cli.run([args[0]])["error"]["code"] == 6
        assert cli.run([args[0], "--page", "3"])["error"]["code"] == 2
        empty = """<html><div class="qhealth__search-result-count">
            <h2>No results for 'Queensland'</h2></div>
            <a href="https://www.breastscreen.qld.gov.au/find-a-location?origin&#x3D;-23.38%2C150.51">Map</a></html>"""
        spans = "".join(f'<span id="search-{key}">0</span>' for key in ("page-start", "page-end", "total-matching"))
        zero = empty.replace("<h2>No results for 'Queensland'</h2>", spans)
        # Zero counts alone are not the finder's own way of saying there are no results.
        fetch.return_value = zero
        assert cli.run([args[0]])["error"]["code"] == 6
        start = empty.index("<div")
        block = empty[start:empty.index("</div>") + 6]
        link = empty[empty.index("<a "):empty.index("</html>")]
        for old, new in (("-23.38", "-22.38"), ("?origin", "?place"),
                         ("</html>", "<a rel='next' href='/find-a-location?start_rank=11'>2</a></html>"),
                         ("</html>", '<button data-href="?page=2">Next</button></html>'),
                         ("</html>", "<p>Unable to load results</p></html>"),
                         ("</html>", "<p>The search is still loading</p></html>"),
                         ("</div>", ""), ("<div", "<div hidden"), ("<div", "<div hidden/><div"),
                         ("<html>", "<html><style>.qhealth__search-result-count h2{display:none}</style>"),
                         (block, "<!--" + block + "-->"), (block, "<template>" + block + "</template>"),
                         (block, "<div hidden>" + block + "</div>"),
                         (block, "<details><summary>More</summary>" + block + "</details>"),
                         (link, "<!--" + link + "-->"), (link, "<div hidden>" + link + "</div>"),
                         (link, '<input type="hidden" name="origin" value="-23.38,150.51">'),
                         (link, '<input name="origin" placeholder="-23.38,150.51">')):
            assert old in empty
            fetch.return_value = empty.replace(old, new)
            assert cli.run([args[0]])["error"]["code"] == 6, new
        fetch.return_value = empty
        data = cli.run([args[0]])
        assert "error" not in data and data["results"] == [] and "No screening sites listed" in data["meta"]["warning"]
        for query in ([args[0], "--page", "13"],):
            error = cli.run(query)["error"]
            assert error["code"] == 2 and error["type"] == "invalid_input", error
            assert "No matching page" in error["message"]
        for bad in ("", empty[:-7], empty.replace("Queensland", "Elsewhere"),
                    "<html><!--" + empty + "--></html>", html.replace("</html>", empty[6:]),
                    html.replace("</html>", "<a rel='next' href='/find-a-location'>3</a></html>"),
                    html[:-10], html.replace("-23.38", "-22.38"), html.replace("Street address:", "Changed"),
                    html.replace("Next due May 2028", ""), html.replace("list_title", "title"),
                    html.replace('page-start">11', 'page-start">1')):
            fetch.return_value = bad
            assert cli.run(args)["error"]["code"] == 6
        fetch.return_value = html.replace('page-start">11', 'page-start">0').replace(
            'page-end">11', 'page-end">0').replace('total-matching">11', 'total-matching">0').replace(
            'service-list_item', 'renamed_item')
        assert cli.run([args[0]])["error"]["code"] == 6
        from contract_test import assert_empty_text
        fetch.return_value = empty
        assert_empty_text(cli.main, [args[0]], "Site availability is unknown")
        fetch.side_effect = cli.nzfetch.RateLimited("429", retry_after="60")
        assert cli.run(args)["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert cli.run(args)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.run(args)["error"]["code"] == 5


if __name__ == "__main__":
    check_fixtures()
    print("[PASS] fixture finder pages, empty results and errors")
    data = cli.run(["--origin=-26.72,153.06"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live finder", data["error"]["type"], data["error"]["message"])
        raise SystemExit(0)
    assert "error" not in data, data.get("error")
    assert len(data["results"]) == 10
    print("[PASS] live finder returned ten locations")
