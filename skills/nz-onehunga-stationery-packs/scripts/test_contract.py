#!/usr/bin/env python3
"""Verify year isolation, failure handling and the full page sequence offline."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, SECOND, DETAIL, check_fixture

TITLE = ["2027", "--title", "Example"]
CODE = ["2027", "--code", "a2"]


def run(args, code, page=PAGE, second=SECOND, detail=DETAIL, redirects=None, size=1):
    output = StringIO()
    replies = iter([page, second, detail])

    def response(url, **kwargs):
        body = next(replies)
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", (redirects or {}).get(url, url)

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response) as fetch, \
            patch.object(cli, "PAGE_SIZE", size), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] == cli.URL
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    else:
        assert fetch.call_args_list[1].args[0] == cli.URL + "?page=2"
        if "--code" in args:
            assert fetch.call_args_list[2].args[0] == result["results"][0]["url"]
    return result


def check_cli():
    check_fixture()
    data = run(TITLE, 0)
    assert data["meta"]["total"] == 1 and data["meta"]["pages"] == 2
    assert data["results"][0]["code"] == "A2" and "description_lines" not in data["results"][0]
    assert run(CODE, 0)["results"][0]["description_lines"][2] == "1x pen"
    comparison = ('<div class="textrow div_P1"><span class="spn_P1" '
                  'style="text-decoration: line-through;">$20.00</span></div>')
    sale = SECOND.replace("</li>", comparison + "</li>")
    row = run(TITLE, 0, second=sale)["results"][0]
    assert row["price_nzd"] == "14.00" and row["comparison_nzd"] == "20.00"
    with patch.object(cli, "fetch", side_effect=[PAGE.replace("14.00", "0.00"), sale]), \
            patch.object(cli, "PAGE_SIZE", 1), redirect_stdout(StringIO()) as output:
        assert cli.main(TITLE) == 0
    assert "Skipped Example School" in output.getvalue() and "Crossed-out price NZD 20.00" in output.getvalue()
    for hidden in (SECOND, sale.replace(" onsale", ""), sale.replace("line-through", "none"),
                   sale.replace('div_P1">', 'div_P1" style="display: none">'),
                   sale.replace("text-decoration", "display:none;text-decoration")):
        assert run(TITLE, 0, second=hidden)["results"][0]["comparison_nzd"] is None
    for args in (["2026", "--code", "a2"], ["2027", "--title", "missing"], ["27", "--title", "x"],
                 ["2027", "--code", " "], ["2027"]):
        run(args, 2)
    for old, new in (("2026", "unknown"), ("$14.00", "N/A"), ("spn_ISD", "missing"),
                     ("</li>", ""), ("a1.aspx", "a_1.aspx"), ("Example", "Exa\ufffdmple")):
        broken = PAGE.replace(old, new)
        result = run(TITLE, 0, broken)
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 1
        skip, = meta["skipped"]
        assert skip["page"] == skip["position"] == 1
        if old == "$14.00":
            assert skip["code"] == "A1" and "Example School" in skip["title"]
        run(["2026", "--title", "Example"], 6, broken)
    duplicate = PAGE.replace("</ul>", PAGE[PAGE.index("<li>"):PAGE.index("</ul>")] + "</ul>")
    meta = run(TITLE, 0, duplicate, size=2)["meta"]
    assert meta["skipped_count"] == 2 and all(r["code"] == "A1" for r in meta["skipped"])
    assert [(r["page"], r["position"]) for r in meta["skipped"]] == [(1, 1), (1, 2)]
    # A bad title can still have the same product URL as the next page.
    damaged = PAGE.replace("a1.aspx", "a2.aspx").replace("Example", "Exa\ufffdmple")
    run(CODE, 6, page=damaged)
    run(CODE, 6, page=damaged.replace("spn_ISD", "missing"))
    for old, new in (("include GST", "exclude GST"), ("School Stationery Packs", "Maintenance"),
                     ("page=2", "page=5"), ("Next", "Link"), ("</html>", "")):
        run(TITLE, 6, PAGE.replace(old, new))
    for label, query in (("Year 2", "Year 2"), ("Term 3", "term 3"), ("Room 1-4", "Room 1–4")):
        result = run(["2027", "--title", "“Exāmple” " + query], 0,
                     second=SECOND.replace("Year 2", label))
        assert result["results"][0]["code"] == "A2"
    run(["2027", "--title", "Room 1"], 2, second=SECOND.replace("Year 2", "Room 10"))
    run(["2027", "--title", "Year 2 Room 1"], 2, second=SECOND.replace("Year 2", "Year 2 Room 10"))
    run(["2027", "--title", "Year 2 Stationery Pack 20"], 0)
    run(["2027", "--title", "Other Year 2"], 2)
    run(CODE, 6, detail=DETAIL.replace("pen", "\ufffd"))
    for bad in ("", PAGE, SECOND.replace("a2.aspx", "a1.aspx")):
        run(TITLE, 6, second=bad)
    for old, new in (("2027", "2026"), ("14.00", "21.00"), ("A2", "A1"), ("longdescription", "summary")):
        run(CODE, 6, detail=DETAIL.replace(old, new))
    run(TITLE, 5, second=cli.nzfetch.FetchError("down"))
    run(CODE, 4, detail=cli.nzfetch.Blocked("challenge"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(TITLE, 4, limited)["error"]["retry_after"] == "60"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty_listing():
    import re
    page = re.sub("<a href=.*?</a>", "", PAGE, count=1)
    empty = re.sub("<li>.*?</li>", "", page, flags=re.S)
    run(CODE, 6, empty)
    next_link = '<link rel="next" href="https://www.obsonline.co.nz/school-stationery-packs/g42.aspx?page=2"/>'
    run(TITLE, 6, page.replace("<html>", "<html>" + next_link))
    run(TITLE, 0, PAGE.replace("<html>", "<html>" + next_link))
    run(TITLE, 6, PAGE.replace("<html>", "<html>" + next_link.replace("page=2", "page=3")))
    run(TITLE, 6, second=re.sub("<li>.*?</li>", "", SECOND, flags=re.S))
    run(TITLE, 6, page.replace("<li>", "<item>"))
    run(TITLE, 6, redirects={cli.URL + "?page=2": cli.URL})
    run(TITLE, 0, redirects={cli.URL + "?page=2": cli.URL + "/?page=2"})


if __name__ == "__main__":
    check_empty_listing()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["years", "catalogue pagination", "pack detail", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
