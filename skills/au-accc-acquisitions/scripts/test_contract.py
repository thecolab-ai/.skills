#!/usr/bin/env python3
"""Offline register checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
ARGS = ["--title", "Woolworths", "--json"]


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]

    def run(*responses, args=ARGS):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=responses) as fetch:
            result = cli.run(args)
            for call in fetch.call_args_list:
                assert call.kwargs["allowed_hosts"] == {cli.HOST}
                assert call.args[0].startswith(cli.SOURCE)
            return result

    banner = '<div class="views-row"><div class="block-content--type-accc-site-notification">Holiday</div></div>'
    assert run(sample.replace("<body>", "<body>" + banner))["meta"]["total"] == 2
    data = run(sample)
    first, second = data["results"]
    assert first["case_number"] == "MN-05073" and first["date"] == "2026-12-21"
    assert first["stage"] == "Phase 1 - initial assessment"
    assert first["determination_publication_date"] is None
    assert second["case_type"] == "Waiver" and second["date"] == "2026-11-04"
    assert second["determination_publication_date"] == "2026-11-24" and second["stage"] is None
    assert data["meta"]["total"] == 2 and data["meta"]["retrieved_at"].endswith("Z")
    print("[PASS] fixture case numbers, stages and distinct publication and application dates")

    for term in ("services", "holdings", "acquisition of"):
        echoed = sample.replace('value="Woolworths"', f'value="{term}"')
        echoed = echoed.replace("<h3> Woolworths", "<h3> Example Service Holding Acquisition")
        result = run(echoed, args=["--title", term])
        assert result["meta"]["returned"] == 2 and "word stems" in result["meta"]["warning"]
        assert run(sample, args=["--title", term])["error"]["code"] == 6
    wrong_case = sample.replace('name="title" value="Woolworths"', f'name="{cli.CASE}" value="MN-05073"')
    assert run(wrong_case, args=["--case", "MN-05073"])["error"]["code"] == 6

    def link(n, label):
        return f'<a class="page-link" href="?title=Woolworths&amp;page={n}" title="{label}">page</a>'

    def add(page, extra):
        return page.replace("</body>", extra + "</body>")

    first = add(sample, link(0, "Current page") + link(1, "Go to next page") + link(1, "Go to last page"))
    second = add(sample.replace("05073", "10000").replace("55049", "10001"), link(1, "Current page"))
    with patch.object(cli, "SIZE", 2):
        meta = run(first, second)["meta"]
        assert meta["partial"] and meta["next_page"] == 2 and meta["total"] == 4
        last = run(second, args=ARGS + ["--page", "2"])["meta"]
        assert last["paging_finished"] and last["next_page"] is None
        partial = run(first.replace("Under assessment", "", 1), second.replace("Under assessment", "", 1))
        assert partial["meta"]["total"] == 4 and len(partial["results"]) == 1
        assert partial["meta"]["skipped"] == ["Page 1 listing 1", "Page 2 listing 1"]
        assert run(first, first)["error"]["code"] == 6
    assert run(first)["error"]["code"] == 6
    print("[PASS] fixture final page, totals, repeated and truncated pages")

    for old, new in (("Under assessment", ""), ("2026-11-24", "2026-11-25"),
                     ("Case number", "Number"), ("<h3> Woolworths", "<h3> �")):
        partial = run(sample.replace(old, new, 1))
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["total"] == 2 and len(partial["results"]) == 1
    for old, new in (("Case number", "Number"),
                     ('value="Woolworths"', 'value="Other"'), ("<footer>", ""),
                     ('<input name="title"', '<input type="hidden" name="title"'),
                     ('<input name="title" value="Woolworths">', '<template><input name="title" value="Woolworths"></template>'),
                     ("views-row", "other"), ("Acquisition status", "State")):
        error = run(sample.replace(old, new))
        assert error["error"]["code"] == 6 and error["results"] == []
    prefix = sample.split('<div class="view-content">')[0]
    marker = """<div class="view-empty"><p>Couldn't find any matches.</p></div>"""
    prefix = prefix.replace("<body>", "<body><main>")
    end = "</main><footer></footer></body></html>"
    empty = prefix + marker + end
    real = empty.replace("<p>Couldn't find any matches.</p>", "<strong>Couldn't find any matches.</strong><br> "
                         "Try broadening your search by: <ul><li>Adjusting your filter selections.</li></ul>")
    assert run(real)["results"] == [] and "error" not in run(real)
    for damage in ("<p>Unable to load results. Please try again later.</p>", "</tr>", "<div><a href=",
                   "<a rel='next' href='?title=Woolworths&amp;page=1'>More</a>"):
        assert run(real.replace("</h1>", "</h1>" + damage))["error"]["code"] == 6, damage
    for tag in ("template", "div hidden"):
        hidden = real.replace(marker[:24], f"<{tag}>" + marker[:24]).replace("</main>", f"</{tag.split()[0]}></main>")
        assert run(hidden)["error"]["code"] == 6, tag
    assert run(add(sample, "<a rel='next' href='?page=1'>More</a>"))["error"]["code"] == 6
    for invalid in (prefix + "1 result" + marker + end,
                    prefix + "<!--" + marker + "-->" + end,
                    prefix + "</main><footer>" + marker + "</footer></html>",
                    empty.replace("</footer>", "")):
        assert run(invalid)["error"]["code"] == 6
    data = run(empty)
    assert "error" not in data and data["results"] == []
    from contract_test import assert_empty_text
    with patch.object(cli, "run", return_value=data):
        assert_empty_text(cli.main, ["--title", "Woolworths"], "No acquisitions listed for this search")
    for args in (["--case", "1234"], ["--page", "0"], ["--title", " "], ["--bad"]):
        assert run(args=args)["error"]["code"] == 2
    print("[PASS] fixture invalid query, unknown title and changed page")

    assert run(cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"
    print("[PASS] fixture blocked, unavailable and rate limited requests")


if __name__ == "__main__":
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
