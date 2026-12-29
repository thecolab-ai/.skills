#!/usr/bin/env python3
"""Offline Airconditioning Online checks."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from smoke_test import PAGE, TERM, fixture_checks, reply, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert run("")[0] == run(TERM, "--page", "0")[0] == run("../test")[0] == 2
        fetch.assert_not_called()
        for bad in ("", PAGE[:-12], PAGE.replace(TERM, "other"), PAGE.replace("tb-woo-price", "other")):
            fetch.return_value = reply(bad)
            assert run(TERM)[0] == 6
        fetch.return_value = reply(PAGE.split("</title>")[0] + "</title>No products were found matching your selection.</html>")
        assert run(TERM)[0] == 0
        fetch.return_value = reply(PAGE.replace("tb-woo-price", "other", 1))
        code, doc = run(TERM)
        assert not code and len(doc["meta"]["skipped"]) == 1 and not doc["meta"]["complete"]
        fetch.return_value = reply(PAGE.replace("&#36;1,105.00", "").replace("2.5 kW Cooling 3.2 kW Heating", "Cooling: 2.5kW Heating: 3.2kW"))
        code, doc = run(TERM)
        assert not code and doc["results"][0]["price_text_aud"] is None
        assert doc["results"][0]["cooling_kw"] == "2.5" and not doc["meta"]["complete"]
        assert doc["results"][1]["heating_kw"] == "3.2"
        pager = ('<span aria-label="Page 1" class="page-numbers current">1</span><a aria-label="Page 2">2</a>'
                 f'<a class="next page-numbers" href="{cli.search_url(TERM, 2)}">Next</a>')
        fetch.return_value = reply(PAGE + pager)
        code, doc = run(TERM)
        assert not code and doc["meta"]["next_page"] == 2 and doc["meta"]["total"] is None
        fetch.return_value = reply(PAGE + pager.replace("/page/2/", "/page/4/"))
        assert run(TERM)[0] == 6
        single = (Path(__file__).resolve().parents[1] / "tests/fixtures/product.html").read_text()
        url = single.split('href="')[1].split('"')[0]
        fetch.return_value = reply(single + PAGE, url)
        assert run(TERM)[0] == 6
        code, doc = run("AH24S2S")
        assert not code and len(doc["results"]) == 1 and doc["results"][0]["heating_kw"] == "8.6"
        fetch.return_value = reply(single + '"priceValidUntil":"2020-01-01","url":"' + url + '"</html>', url)
        assert run("AH24S2S")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, doc = run(TERM)
        assert code == 4 and doc["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert run(TERM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(TERM)[0] == 5


def check_listing_details():
    sale = ('<del>$1,805.00</del><span class="screen-reader-text">Original price was: $1,805.00.</span>'
            '<ins>&#36;1,105.00</ins><span class="screen-reader-text">Current price is: $1,105.00.</span>'
            '<div class="saved-sale">Save: $700.00</div>')
    limits = '&#36;1,800.00 &ndash; &#36;1,929.00<span class="screen-reader-text">Price range: $1,800.00 through $1,929.00</span>'
    page = PAGE.replace("&#36;1,105.00", sale).replace("&#36;1,929.00", limits)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page)) as fetch:
        code, doc = run("“MSZ–ĀP25”")
        assert not code and fetch.call_args.args[0] == cli.search_url(TERM, 1)
        assert [r["price_text_aud"] for r in doc["results"]] == ["$1,105.00", "$1,800.00 – $1,929.00"]
        first, second = doc["results"]
        assert first["original_price_text_aud"] == "$1,805.00" and first["saving_text_aud"] == "$700.00"
        assert second["original_price_text_aud"] is None and second["saving_text_aud"] is None
        brand = "Mitsubishi Electric"
        fetch.return_value = reply(PAGE.replace(TERM, brand), cli.search_url(brand, 1))
        assert run("Mitsubishi  Electric")[0] == 0
        fetch.return_value = reply(PAGE.replace("1,105", "1,1�5"))
        code, doc = run(TERM)
        assert not code and len(doc["results"]) == doc["meta"]["skipped_count"] == 1
        assert "MSZAP25" in doc["meta"]["skipped"][0] and not doc["meta"]["complete"]
        title = next(line for line in PAGE.splitlines() if 'aria-label="Post Title"' in line)
        fetch.return_value = reply(PAGE.replace(title, title + title))
        code, doc = run(TERM)
        assert not code and doc["meta"]["skipped_count"] == 1 and len(doc["results"]) == 1
        assert "MSZAP25" in doc["meta"]["skipped"][0]
        extra = '<a aria-label="Post Title" href="">Unlinked model</a>'
        fetch.return_value = reply(PAGE.replace(title, title + extra))
        code, doc = run(TERM)
        assert not code and doc["meta"]["skipped_count"] == 1 and len(doc["results"]) == 1

        single = (Path(__file__).resolve().parents[1] / "tests/fixtures/product.html").read_text()
        url = single.split('href="')[1].split('"')[0]
        table = ('<table><tr><td>Section</td><td>Specification</td><td>Condition / Detail</td>'
                 '<td>Unit</td><td><strong>AH24S2S</strong></td></tr>'
                 '<tr><td>Rated Capacity</td><td>Heating</td><td>Min / Rated / Max</td>'
                 '<td>kW</td><td>2.40 / 7.80 / 10.60</td></tr>'
                 '<tr><td>Rated Capacity</td><td>Cooling</td><td>Min / Rated / Max</td>'
                 '<td>kW</td><td>1.55 / 7.10 / 8.60</td></tr></table>')
        fetch.return_value = reply(single.replace("</html>", table + "</html>"), url)
        item, = run("AH24S2S")[1]["results"]
        assert item["rated_heating_kw"] == "7.80" and item["heating_kw"] == "8.6"
        assert item["rated_cooling_kw"] == "7.10" and item["capacity_conflicts"] == ["heating"]
        fetch.return_value = reply(single.replace("</html>", table.replace("AH24S2S", "AH24") + "</html>"), url)
        assert "rated_heating_kw" not in run("AH24S2S")[1]["results"][0]
        conflicting = table + table.replace("7.80", "8.60")
        fetch.return_value = reply(single.replace("</html>", conflicting + "</html>"), url)
        item, = run("AH24S2S")[1]["results"]
        assert "rated_heating_kw" not in item and "capacity_conflicts" not in item
        assert item["rated_cooling_kw"] == "7.10"


def check_empty():
    import io
    from contextlib import redirect_stdout, redirect_stderr

    empty = (Path(__file__).resolve().parents[1] / "tests/fixtures/empty.html").read_text()
    term = "zqxv987654"
    url = cli.search_url(term, 1)
    for target in (cli.BASE + "/", url.split("&")[0], url.replace(term, TERM)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(empty, target)):
            assert run(term)[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(empty, cli.search_url(term, 2))):
        assert run(term, "--page", "2")[0] == 6
    visible = empty.replace("</title>", '</title><img aria-hidden="true">')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(visible, url)):
        assert run(term)[0] == 0
    hidden = empty.replace('<div class="nothing-found-message">', '<section hidden><div class="nothing-found-message">').replace('</div>', '</div></section>')
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(hidden, url)):
        assert run(term)[0] == 6
    for flags in (["--json"], []):
        out = io.StringIO()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(empty, url)), redirect_stdout(out), redirect_stderr(out):
            assert cli.main([term, *flags]) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No products listed" in out.getvalue()
    for extra in ("Under maintenance", "Unable to load", "<a rel='next' href='?page=2'>Next</a>"):
        bad = empty.replace("</html>", extra + "</html>")
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(bad, url)), redirect_stdout(io.StringIO()):
            assert cli.main([term, "--json"]) == 6


if __name__ == "__main__":
    check_listing_details()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["prices", "capacities", "paging", "network failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
