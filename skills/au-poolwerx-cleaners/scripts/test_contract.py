#!/usr/bin/env python3
"""Offline Poolwerx checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGE, SKU, fixture_checks, index, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli, "fetch_text") as fetch:
        assert run("unknown")[0] == run("robotic", "--page", "2")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = index()
        assert run("robotic", "999")[0] == run("robotic", "../cart")[0] == 2
        for bad in ("", PAGE[:-20], PAGE.replace("serverSpecifications", "old"), PAGE.replace("Cable", "Brand"),
                    PAGE.replace("AW4", "AW6"), PAGE.replace(f" {SKU} ", " WR000481 ")):
            fetch.side_effect = [index(), bad]
            assert run("robotic", SKU)[0] == 6
        fetch.side_effect = [index(), PAGE.replace("2 years", "")]
        code, doc = run("robotic", SKU)
        assert not code and not doc["meta"]["complete"] and doc["results"][0]["missing_fields"] == ["Warranty"]
        fetch.side_effect = [index(3, 2)]
        code, doc = run("robotic")
        assert not code and not doc["meta"]["paging_finished"] and doc["meta"]["omitted"] == 2
        next_page = index().replace("</html>", "<a rel='next' href='?page=2'>Next</a></html>")
        fetch.side_effect = [next_page]
        assert run("robotic", "999")[0] == 6
        fetch.side_effect = [next_page]
        code, doc = run("robotic")
        assert code == 0 and not doc["meta"]["paging_finished"] and not doc["meta"]["complete"]
        unlinked = dict(abstractName="Aquawize AW5", brandName="Poolwerx", defaultConcreteSku="99996214-AWI",
                        url="/shop/robotic-pool-cleaners/poolwerx-aquawize-aw5/99996214-AWI")
        for partial, finished in ((index(2, extra=unlinked), True), (index(2, 2), False)):
            fetch.side_effect = [partial]
            code, doc = run("robotic", "99996214-AWI")
            meta = doc["meta"]
            assert code == 6 and "unknown" in doc["error"]["message"]
            assert meta["total"] == 2 and meta["omitted"] == 1 and not meta["complete"]
            assert meta["paging_finished"] == finished and bool(meta["skipped"]) == finished
        for bad in (index(0), index().replace("products_list", "other"), index().replace("href=", "other=")):
            fetch.side_effect = [bad]
            assert run("robotic")[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, doc = run("robotic")
        assert code == 4 and doc["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert run("robotic")[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run("robotic")[0] == 5


def check_empty_results():
    import re
    page = re.sub(r"\[.*?\]", "[]", index(0, 0))
    page = re.sub("<a .*?</a>", "", page)
    import io
    from contextlib import redirect_stdout

    with patch.object(cli, "fetch_text", return_value=page):
        for args in (["robotic"], ["robotic", SKU]):
            code, doc = run(*args)
            assert code == 0 and doc["results"] == [] and doc["meta"]["complete"]
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(args) == 0
            assert "No cleaners listed" in out.getvalue()
        assert run("robotic", " ’ ")[0] == 2
    for bad in (page.replace("totalPages&quot;: 0", "totalPages&quot;: 2"),
                page.replace("totalProducts&quot;: 0", "totalProducts&quot;: false"),
                page.replace("</html>", "<a rel='next' href='?page=2'>Next</a></html>"),
                page.replace("</html>", "Unable to load products</html>"),
                re.sub(r"\[.*?\]", "[]", index(0, 0)), index(2, 1), index(1, 2)):
        with patch.object(cli, "fetch_text", return_value=bad):
            assert run("robotic")[0] == 6, bad
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(index().encode(), "", cli.BASE + "/shop/")):
        assert run("robotic")[0] == 6


def check_answers():
    import html
    overview = "<h3>Key Features:</h3><p></p><ul><li><strong>Cable:</strong> 15m</li></ul>"
    extra = '<div x-data="{ serverOverview: ' + html.escape(json.dumps(overview)) + ' }"></div>'
    detail = PAGE.replace("</html>", extra + "</html>")
    for query in ("99996211–ĀWI", "“Aquawize AW4”", "poolwerx Aquawize AW4"):
        with patch.object(cli, "fetch_text", side_effect=[index(), detail]):
            code, doc = run("robotic", query)
            assert not code and doc["results"][0]["sku"] == SKU
            assert doc["results"][0]["specifications"]["Cable"] == "18m with swivel"
            assert doc["results"][0]["key_features"] == ["Cable: 15m"]
            assert "disagree" in doc["meta"]["note"]
    with patch.object(cli, "fetch_text", return_value=index()):
        assert "Supply" in run("robotic", " ’ ")[1]["error"]["message"]
    other = dict(abstractName="Aquawize AW4", brandName="Other", defaultConcreteSku="B2",
                 url="/shop/robotic-pool-cleaners/other/B2")
    listing = index(2, extra=other)
    with patch.object(cli, "fetch_text", return_value=listing):
        code, doc = run("robotic")
        assert not code and doc["meta"]["skipped_count"] == 1
        assert doc["meta"]["skipped"] == ["item 2 B2 Aquawize AW4"]
        assert run("robotic", "Aquawize AW4")[0] == 6
    linked = listing.replace("</html>", '<a href="' + other["url"] + '/"></a></html>')
    collision = linked.replace("B2", "99996211--AWI")
    with patch.object(cli, "fetch_text", side_effect=[collision, PAGE]):
        code, doc = run("robotic", SKU.lower())
        assert code == 0 and doc["results"][0]["sku"] == SKU
    with patch.object(cli, "fetch_text", return_value=collision):
        assert "Ambiguous SKU" in run("robotic", "99996211–ĀWI")[1]["error"]["message"]
    duplicate = linked.replace("B2", SKU)
    with patch.object(cli, "fetch_text", side_effect=[duplicate, PAGE]) as fetch:
        code, doc = run("robotic", SKU)
        assert code == 6 and doc["meta"]["skipped_count"] == 2
        assert fetch.call_count == 1
    second = index().replace('currentPage&quot;: 1', 'currentPage&quot;: 2')
    with patch.object(cli, "fetch_text", return_value=second):
        assert run("robotic")[0] == 6
    with patch.object(cli, "fetch_text", return_value=linked):
        assert "Ambiguous" in run("robotic", "Aquawize AW4")[1]["error"]["message"]


if __name__ == "__main__":
    check_answers()
    check_empty_results()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["specifications", "listing integrity", "network failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
