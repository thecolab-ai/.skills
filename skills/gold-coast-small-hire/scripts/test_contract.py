#!/usr/bin/env python3
"""Offline Small Hire category checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INDEX, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch") as fetch:
        assert run("unknown")[0] == run("lawn-care", "--page", "2")[0] == 2
        fetch.assert_not_called()
        for invalid in ("", PAGE[:-10], PAGE.replace("product-excerpt", "removed"),
                        PAGE.replace("lawn-care", "other"), PAGE.replace(".content-product", ".moved")):
            fetch.side_effect = [INDEX, invalid]
            assert run("lawn-care")[0] == 6
        for invalid in ("", INDEX.replace("3 products", "0 products"), INDEX.replace("3 products", "2 products")):
            fetch.side_effect = [invalid, PAGE]
            assert run("lawn-care")[0] == 6
        for page in (PAGE.replace("POA", ""), PAGE.replace("dakota-410", "../bad"),
                     PAGE.replace("product/top-dresser-dakota-410", "product/lawn-aerator")):
            fetch.side_effect = [INDEX, page]
            code, doc = run("lawn-care")
            assert not code and not doc["meta"]["complete"] and len(doc["results"]) == 2
            assert doc["meta"]["skipped"] == ["Top Dresser – Dakota 410"]
        for index, page in ((INDEX.replace("3 products", "4 products"), PAGE),
                            (INDEX, PAGE + '<a rel="next">')):
            fetch.side_effect = [index, page]
            code, doc = run("lawn-care")
            assert not code and not doc["meta"]["complete"] and not doc["meta"]["paging_finished"]
        fetch.side_effect = [INDEX, cli.nzfetch.RateLimited("HTTP 429", retry_after="60")]
        code, doc = run("lawn-care")
        assert code == 4 and doc["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert run("lawn-care")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("lawn-care")[0] == 5


def check_empty():
    index = INDEX.replace("3 products", "0 products")
    blank = PAGE.split("<h2", 1)[0] + "</html>"
    with patch.object(cli, "fetch", side_effect=[index, blank]):
        assert run("lawn-care")[0] == 6


def check_redirects():
    from unittest import TestCase
    url = cli.ROOT + "lawn-care/?view_mode=list"
    equivalent = cli.ROOT + "lawn-care?view_mode=list"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', equivalent)):
        assert cli.fetch(url) == "page"
    for target in (cli.ROOT, cli.ROOT + "lawn-care/"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'page', 'text/html', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch(url)


def check_products():
    import io
    from contextlib import redirect_stderr, redirect_stdout

    with patch.object(cli, "fetch") as fetch:
        for args in (["lawn-care", "--product", " ’ "], ["lawn-care", "--product", "absent"]):
            fetch.side_effect = [INDEX, PAGE]
            assert run(*args)[0] == 2
        fetch.side_effect = [INDEX, PAGE]
        code, doc = run("“Lāwn–Care”", "--product", "Tōp   Dresser-Dakota")
        assert code == 0 and doc["results"][0]["rates_text"] == "POA"
        meta = doc["meta"]
        assert meta["category"] == "lawn-care" and meta["complete"]
        assert meta["returned"] == 1 and meta["omitted"] == 0 and meta["total"] == 3
        assert fetch.call_args.args[0] == cli.ROOT + "lawn-care/?view_mode=list"
        for label, slug in (("Clearing & Cutting", "clearing-cutting"),
                            ("Boring & Trenching", "boring-trenching"),
                            ("Chippers & Stump Grinders", "chippers-stump-grinders")):
            fetch.side_effect = [s.replace("lawn-care", slug) for s in (INDEX, PAGE)]
            assert run(label)[1]["meta"]["category"] == slug
        fetch.side_effect = [INDEX, PAGE.replace("Lawn Aerator", "Chainsaw – 20″")]
        assert run("Lawn Care", "--product", 'chainsaw - 20"')[1]["results"][0]["name"] == "Chainsaw – 20″"
        for damaged in (PAGE.replace("POA", "POA\ufffd"), PAGE.replace("POA", "POA&#xfffd;"),
                        PAGE.replace("POA", "<del>$30</del>"),
                        PAGE.replace("POA", "<d\ufffdl>$30</del>"),
                        PAGE.replace("POA", "<span hidden>$500</span>POA"),
                        PAGE.replace("POA", "<template>$500</template>"),
                        PAGE.replace("POA", '<span style="display: none">$50</span>')):
            fetch.side_effect = [INDEX, damaged]
            code, doc = run("lawn-care")
            assert code == 0 and len(doc["results"]) == 2
            assert doc["meta"]["skipped"] == ["Top Dresser – Dakota 410"]
            assert doc["meta"]["skipped_count"] == doc["meta"]["omitted"] == 1
            fetch.side_effect = [INDEX, damaged]
            code, doc = run("lawn-care", "--product", "Dakota")
            assert code == 6 and doc["meta"]["skipped_count"] == 1
        fetch.side_effect = [INDEX.replace("3 products", "4 products"), PAGE]
        assert run("lawn-care", "--product", "missing")[0] == 6
        fetch.side_effect = [INDEX.replace("3 products", "4 products"), PAGE]
        with redirect_stderr(io.StringIO()) as err:
            assert cli.main(["lawn-care", "--product", "missing"]) == 6
        assert "Omitted: 1" in err.getvalue() and "Paging finished: False" in err.getvalue()
        for pager in ("<a rel = 'next'>Next</a>", "<a class='page-numbers next'>2</a>"):
            fetch.side_effect = [INDEX, PAGE.replace("</html>", pager + "</html>")]
            code, doc = run("lawn-care", "--product", "missing")
            assert code == 6 and not doc["meta"]["paging_finished"]
        fetch.side_effect = [INDEX, PAGE.replace("product-excerpt", "removed")]
        code, doc = run("lawn-care")
        assert code == 6 and doc["meta"]["skipped_count"] == 3
        fetch.side_effect = [INDEX, PAGE.replace("POA", "POA\ufffd")]
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(["lawn-care", "--product", "aerator"]) == 0
        assert "Skipped: 1" in out.getvalue() and "Dakota 410" in out.getvalue()


if __name__ == "__main__":
    check_products()
    check_redirects()
    check_empty()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["hire rates", "incomplete listings", "network failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
