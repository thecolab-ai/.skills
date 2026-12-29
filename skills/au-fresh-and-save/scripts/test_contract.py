#!/usr/bin/env python3
"""Offline store, price, consistency and network tests."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import ARGS, check_fixture


def check_cases():
    page = check_fixture()
    aldi = page[page.index('<div class="fnspc__panel'):].replace("panel-main", "panel-aldi").replace("Coles", "ALDI")
    aldi = aldi.replace("23 December", "22 December").replace("2.45", "2.10")
    combined = page.partition("</div></div></html>")[0] + "</div>" + aldi
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        args = ["prices", "Beerwah", "--vs", "aldi"]
        for tail in ("/", "/?vs=coles", "/?vs=aldi&vs=coles"):
            fetch.return_value = (combined.encode(), "text/html", cli.BASE + "beerwah" + tail)
            assert cli.request(args)["error"]["code"] == 6
        fetch.return_value = (combined.encode(), "text/html", cli.BASE + "beerwah?vs=aldi")
        assert cli.request(args)["results"]
    with patch.object(cli, "fetch_text", return_value=combined) as fetch, patch.object(cli, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 23)
        for args in (["prices", "unknown", "--vs", "coles"], ["prices", "Beerwah", "--vs", "unknown"]):
            assert cli.request(args)["error"]["code"] == 2
        fetch.assert_not_called()
        assert cli.request(ARGS + ["--match", "nothing"])["error"]["code"] == 2
        summary = '<p class="fnspc__summary-meta">Based on 1 comparable lines.</p>'
        assert summary in page
        for wrapper in ("<template>{}</template>", '<div hidden>{}</div>', "<!--{}-->", "<script>{}</script>"):
            fetch.return_value = page.replace(summary, wrapper.format(summary))
            assert cli.request(ARGS)["error"]["code"] == 6
        fetch.return_value = combined
        info = cli.request(["prices", "Beerwah", "--vs", "ALDI"])["meta"]
        assert info["latest_data"] == "2026-12-22" and info["basket_competitor_aud"] == "2.10"
        fetch.return_value = combined.replace('class="fnspc__updated"', 'class="other"', 1)
        assert cli.request(ARGS)["error"]["code"] == 6
        fetch.return_value = page.replace("2026", "2020") + "\n<!-- WP Rocket -->"
        old = cli.request(ARGS + ["--match", "Sámple-500g"])
        assert old["results"][0]["product"] == "Sample 500g"
        assert "over a week old" in old["meta"]["warning"]
        for before, after in (("2026", "2030"), ("1 comparable", "2 comparable"),
                              ("Beerwah", "Armidale"), ("1.23", "2.23"), ("$2.45", "2.45"),
                              ("Coles", "ALDI"), ("</html>", ""), ("</html>", '<a rel="next"></a></html>')):
            fetch.return_value = page.replace(before, after, 1)
            failure = cli.request(ARGS)
            assert failure["error"]["code"] == 6 and not failure["results"]
        fetch.return_value = ""
        assert cli.request(ARGS)["error"]["code"] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
        error = cli.request(ARGS)["error"]
        assert error["code"] == 4 and error["retry_after"] == "20"
        fetch.side_effect = cli.nzfetch.Blocked("challenge")
        assert cli.request(ARGS)["error"]["code"] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert cli.request(ARGS)["error"]["code"] == 5


def check_partial():
    page = check_fixture()
    line = page.split("<tbody>")[1].split("</tbody>")[0]
    broken = line.replace("Sample 500g", "Bad pack").replace("$1.23", "unknown")
    page = page.replace("Based on 1", "Based on 2").replace("$1.23", "$2.46", 1).replace("$2.45", "$4.90", 1)
    page = page.replace("</tbody>", broken + "</tbody>")
    saving = ('<p class="fnspc__saving-label">vs Coles</p><p class="fnspc__saving-amount">$2.44</p>'
              '<p class="fnspc__saving-percent">49.8%</p>')
    with patch.object(cli, "fetch_text", return_value=page.replace("</table>", "</table>" + saving)) as fetch:
        result = cli.request(ARGS + ["--match", "Sāmple–500g"])
        info = result["meta"]
        assert info["skipped_count"] == 1 and info["skipped"] == ["Bad pack"]
        assert info["returned"] == 1 and info["total"] == 2 and info["partial"]
        assert "Bad pack" in info["warning"] and "cannot be fully checked" in info["warning"]
        assert info["basket_saving_aud"] == "2.44" and info["basket_saving_percent"] == "49.8%"
        assert cli.request(ARGS + ["--match", "bad"])["error"]["code"] == 6
        fetch.return_value = fetch.return_value.replace("vs Coles", "vs ALDI")
        assert "basket_saving_aud" not in cli.request(ARGS)["meta"]
        fetch.return_value = page.replace("$2.46", "$1.23").replace("<tr>", '<tr class="line">')
        assert cli.request(ARGS)["meta"]["skipped"] == ["Bad pack"]
        fetch.return_value = page.replace("$2.46", "$1.20")
        assert cli.request(ARGS)["error"]["code"] == 6
        fetch.return_value = ('<html><ul class="fnspc__picker-list"><li><a href="' + cli.BASE +
                              'beerwah/">Beerwah</a></li><li>Broken store</li></ul></html>')
        result = cli.request(["stores"])
        assert result["meta"]["skipped"] == ["Broken store"] and result["results"][0]["store"] == "Beerwah"
        fetch.return_value = fetch.return_value.replace("beerwah/", "unknown/")
        assert cli.request(["stores"])["error"]["code"] == 6


def check_directory():
    picker = ('<html><ul class="fnspc__picker-list"><li><a href="' + cli.BASE +
              'beerwah/">Beerwah</a></li></ul></html>')
    with patch.object(cli, "fetch_text", return_value=picker):
        info = cli.request(["stores"])["meta"]
        assert info["partial"] and "armidale" in info["warning"]
        assert info["total"] == info["returned"] == 1


def check_conflicting_prices():
    page = check_fixture()
    line = page.split("<tbody>")[1].split("</tbody>")[0]
    page = page.replace("Based on 1", "Based on 3").replace("$1.23", "$4.69", 1).replace("$2.45", "$7.35", 1)
    page = page.replace("</tbody>", line.replace("1.23", "2.23") + line.replace("Sample", "Other") + "</tbody>")
    with patch.object(cli, "fetch_text", return_value=page):
        data = cli.request(ARGS)
        assert [r["product"] for r in data["results"]] == ["Other 500g"]
        assert data["meta"]["skipped_count"] == 2 and data["meta"]["total"] == 3
        assert cli.request(ARGS + ["--match", "Sample"])["error"]["code"] == 6


def check_paging():
    page = check_fixture()
    for link in ("<a rel='next' href='/page/2/'>Next</a>", '<a href="?paged=2">2</a>',
                 '<link rel="alternate next" href="/more/">'):
        with patch.object(cli, "fetch_text", return_value=page.replace("</html>", link + "</html>")):
            assert cli.request(ARGS)["error"]["code"] == 6, link


def check_empty_listing():
    import re
    page = (Path(__file__).resolve().parents[1] / "tests/fixtures/prices.html").read_text()
    empty = re.sub("<tbody>.*?</tbody>", "<tbody></tbody>", page, flags=re.S)
    empty = empty.replace("Based on 1", "Based on 0").replace("$1.23", "$0.00").replace("$2.45", "$0.00")

    with patch.object(cli, "fetch_text", return_value=empty):
        data = cli.request(ARGS + ["--match", "bread"])
        assert data["results"] == [] and "No comparable products listed" in data["meta"]["warning"]
    for bad in (empty.replace("<html>", "<html>Service unavailable"),
                empty.replace("<tbody>", "<tbody>unavailable"), empty.replace("</table>", "</table>Maintenance"),
                empty.replace("$0.00", "$1.00", 1), empty.replace("Based on 0", "Based on 1")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert cli.request(ARGS)["error"]["code"] == 6


if __name__ == "__main__":
    check_conflicting_prices()
    check_paging()
    check_directory()
    check_partial()
    check_empty_listing()
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_cases()
    result["checks"].append("prices_dates_and_errors")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
