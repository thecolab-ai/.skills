#!/usr/bin/env python3
"""Check page identities, coverage, display markup and errors offline."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import PAGE, URL, ROOT, fixture
from contract_test import audit_skill


def check(args, response, code=0, final=None):
    def fetch(url, **kwargs):
        if isinstance(response, Exception):
            raise response
        return response.encode(), "text/html", final or url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    result = json.loads(out.getvalue())
    assert result["meta"]["source_url"].startswith(cli.BASE)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["error"]["code"] == code and result["results"] == []
    return result


def scenarios():
    for doc in ("SKILL.md", "references/source-notes.md"):
        assert "Crawl-delay: 10" in (ROOT / doc).read_text()
    fixture()
    args = ["offers"]
    blank = PAGE.split('<div id="category-product-card-')[0] + "<p>Showing 0 products of 0</p></html>"
    doc = check(args, blank)
    assert doc["results"] == [] and "No products listed" in doc["meta"]["warning"]
    for extra in ("Unavailable", "<a rel='next'>Next</a>", "<h5>Another product</h5>"):
        check(args, blank.replace("</html>", extra + "</html>"), 6)
    check(args, blank.replace("<p>", "<script><p>").replace("</p>", "</p></script>"), 6)
    check(args, blank.replace("0 products of 0", "0 products of 1"), 6)
    check(args, PAGE.replace("category-product-card", "tile"), 6)
    check(args, PAGE, 6, final=cli.BASE)
    only = check(args + ["--query", "pencil"], PAGE)
    assert only["meta"]["returned"] == 1 and only["meta"]["total"] == 2
    dotted = PAGE.replace("Sample", "M.A.C", 1)
    assert check(args + ["--query", "‘MĀC’–Pencil"], dotted)["results"][0]["title"] == "M.A.C Pencil"
    assert check(args + ["--query", "M.A.C"], PAGE.replace("Sample", "MAC", 1))["meta"]["returned"] == 1
    assert check(args + ["--query", "M.A.C."], dotted)["meta"]["returned"] == 1
    assert check(args + ["--query", "MAC Pencil"], dotted.replace("M.A.C", "M.A.C."))["meta"]["returned"] == 1
    check(args + ["--query", "125"], PAGE.replace("Pencil", "1.25g Pencil"), 2)
    promo = PAGE.replace("</span></div>", "</span><span>Save 20%</span></div>", 1)
    first, second = check(args, promo)["results"]
    assert first["saving_label"] == "Save 20%" and "saving_label" not in second
    conflict = promo.replace("Save 20%", "Save 20%</span><span>Save 30%")
    assert check(args, conflict)["meta"]["skipped_count"] == 1
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(promo.encode(), "text/html", URL)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
    assert out.getvalue().count("Save 20%") == 1
    damaged = PAGE.replace("Pencil", "Penc\ufffdl")
    meta = check(args, damaged)["meta"]
    assert meta["skipped_count"] == 1 and "card 1" in meta["skipped"][0] and meta["returned"] == 1
    assert check(args + ["--query", "pencil"], damaged, 6)["meta"]["skipped"] == meta["skipped"]
    with patch.object(cli, "SIZE", 2):
        more = PAGE.replace("of <!-- -->2", "of <!-- -->4")
        assert check(args, more)["meta"]["next_page"] == 2
        second = more.replace(URL, URL + "?p=2")
        last = check(args + ["--page", "2"], second)["meta"]
        assert last["paging_complete"] and last["partial"] and last["next_page"] is None
        check(args + ["--page", "2"], more, 6)
        check(args + ["--page", "2"], second, 6, final=URL)
    check(["unknown"], None, 2)
    check(args + ["--page", "0"], None, 2)
    assert check(args + ["--query", "absent"], PAGE, 2)["meta"]["on_page"] == 2
    for old, new in (("$39", "NZ$39"), ("line-through", "other"), ("$53.06", ""),
                     ("powder.html", "pencil.html"), ("<h5>", "<h4>"), ("pencil.html", "bad")):
        bad = PAGE.replace(old, new, 1)
        result = check(args, bad)
        meta = result["meta"]
        assert meta["returned"] == meta["skipped_count"] == 1 and meta["partial"]
        assert "card " in meta["warning"] and meta["on_page"] == 2
    assert "Skipped" in check(args + ["--query", "powder"], PAGE.replace("$53.06", ""), 6)["error"]["message"]
    assert check(args + ["--query", "sample  pencil"], PAGE.replace("Sample", "Sámple"))["meta"]["returned"] == 1
    for old, new in (("</html>", ""), ("<h5>", "<h4>"), ("card-2", "card-1"),
                     ("of <!-- -->2", "of <!-- -->5")):
        check(args, PAGE.replace(old, new), 6)
    check(args, "", 6)
    check(args, cli.nzfetch.UnexpectedReply("HTTP 404"), 6)
    check(args, cli.nzfetch.Blocked("403"), 4)
    check(args, cli.nzfetch.FetchError("timeout"), 5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert check(args, limited, 4)["error"]["retry_after"] == "45"


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    if report["ok"]:
        scenarios()
        report["checks"].append("display prices, RRP, page coverage, failures")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
