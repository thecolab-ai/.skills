#!/usr/bin/env python3
"""Offline Freedom Australia store directory checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_text", return_value=PAGE) as fetch:
        for args in ([""], ["--service", "all"], ["--state", "ZZ"], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        assert run("another")[0] == 2 and run("--service", "collect")[0] == 2
        assert run("2000", "--service", "collect-badge")[0] == 0
        code, doc = run("--state", "vic")
        assert not code and doc["results"][0]["service_links"] is None
        for key in ("</html>", "2 STORES", "2000", "02 5550", "interior-decorator-service",
                    "Available", "name-title", "address-line", "View Details", "services-row"):
            fetch.return_value = PAGE.replace(key, "changed", 1)
            assert run(ITEM)[0] == 6, key
        fetch.return_value = PAGE.replace('</html>', '<a href="/more" rel = "nofollow next">Next</a></html>')
        assert run(ITEM)[0] == 6
        fetch.return_value = ""
        assert run(ITEM)[0] == 6
        fetch.side_effect = cli.nzfetch.FetchError("not found")
        fetch.side_effect.status = 404
        assert run(ITEM)[0] == 2
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


def check_empty():
    empty = PAGE.split("</h3>", 1)[0].replace("2 STORES", "0 STORES") + "</h3></html>"
    for bad in (empty, PAGE.replace("2 STORES", "0 STORES"), empty.replace("</html>", "Unable to load</html>"),
                empty.replace("</html>", "<a rel='next'>Next</a></html>")):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert run(ITEM)[0] == 6


def check_branches():
    import io
    from contextlib import redirect_stdout
    page = PAGE.replace("<h4>", '<a href="mailto:example@freedom.com.au"> example@freedom.com.au </a><h4>')
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        code, data = run("--state", "“New–South Wales”", "--service", "Collect–Badge")
        assert code == 0 and data["results"][0]["email"] == "example@freedom.com.au"
        assert run("--state", "Victōria")[1]["results"][0]["email"] is None
        fetch.return_value = page.replace("> example@", "> wrong@")
        assert run(ITEM)[1]["results"][0]["email"] is None
        fetch.return_value = page.replace("interior-decorator-service", "click-and-collect-on-homewares-customer-care")
        for label in ("Click + Collect", "Click and Collect"):
            assert run("--service", label)[1]["results"][0]["service_links"] == ["collect", "kitchens"]
        for key in ("03 5550", "Sample Road", "Freedom - Sample"):
            fetch.return_value = page.replace(key, "" if "Road" not in key else "\ufffd", 1)
            code, data = run()
            assert code == 0 and len(data["results"]) == 1
            assert data["meta"]["skipped_count"] == 1 and data["meta"]["directory_total"] == 2
            assert data["meta"]["skipped"] == ["Store #2" if "Freedom" in key else "Freedom - Sample"]
            assert run("--state", "vic")[0] == 6
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main([]) == 0
            assert "Skipped 1" in out.getvalue() and "example@freedom.com.au" in out.getvalue()
        for bad in (page.replace("address-line", "changed"), page.replace("<html>", "<html>Under maintenance")):
            fetch.return_value = bad
            assert run()[0] == 6


def check_boundaries():
    with patch.object(cli, "fetch_text") as fetch:
        for link in (cli.ROOT + "?sort=name&amp;page=2", "/store-finder/page/2/"):
            fetch.return_value = PAGE.replace("</html>", f'<a href="{link}">2</a></html>')
            assert run()[0] == 6
        fetch.return_value = PAGE.replace("</html>", '<div class="name-title">Freedom - Extra</div></html>')
        assert run()[0] == 6
        fetch.return_value = PAGE.replace('/interior-decorator-service', 'https://other.invalid/interior-decorator-service')
        assert run(ITEM)[0] == 6
        code, doc = run("Sāmple")
        assert code == 0 and doc["meta"]["skipped_count"] == 1


def check_redirects():
    for final, code in ((cli.ROOT + "/", 0), (cli.ROOT.replace("/AU", "/NZ"), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(PAGE.encode(), "text/html", final)):
            assert run(ITEM)[0] == code


if __name__ == "__main__":
    check_boundaries()
    check_branches()
    check_redirects()
    check_empty()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain(" ’ ") == ""
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["branch details and service links", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
