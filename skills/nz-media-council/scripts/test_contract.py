#!/usr/bin/env python3
"""Check page boundaries, ruling labels and failures offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
INDEX = F["nav"] + F["head"] + F["row"] + "</ul>" + F["nav"] + "</html>"
LIST = ("list", "--page", "1")
SHOW = ("show", "medicana-against-radio-new-zealand")


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    invoke(2, INDEX, *LIST, "--query", "39’23")
    data = invoke(0, INDEX, *LIST, "--query", "córrections")
    row, = data["results"]
    assert row["case_number"] == "3923" and row["meeting_label"] == "30 November 2026"
    assert data["meta"]["source_url"].endswith("?index=100") and data["meta"]["paging_complete"]
    case, = invoke(0, F["detail"], *SHOW)["results"]
    assert case["decision_label"] == "Not Upheld" and case["publications"] == ["Radio NZ"]
    assert row["principles"] == case["principles"] and len(row["principles"]) == 3
    old = INDEX.replace("3923", "0587").replace("30 November 2026", "OCTOBER 1995")
    entry, = invoke(0, old, *LIST)["results"]
    assert entry["case_number"] == "0587" and entry["meeting_label"] == "OCTOBER 1995"


def check_archive_links():
    row = F["row"]
    link = f'href="/rulings/{SHOW[1]}/"'
    shared = INDEX.replace(row, row + row.replace("3923", "3924"))
    data = invoke(0, shared, *LIST)
    first, second = data["results"]
    assert first["slug"] == second["slug"] == SHOW[1] and second["case_number"] == "3924"
    assert data["meta"]["page_total"] == 2 and "shared" in data["meta"]["warning"]
    for empty in ('href=""', '', 'href="https://example.org/"'):
        entry, = invoke(0, INDEX.replace(link, empty), *LIST)["results"]
        assert entry["slug"] is None and entry["url"] is None and entry["case_number"] == "3923"
    document = "/media/website_posts/1661/Example-2021.docx"
    entry, = invoke(0, INDEX.replace(link, f'href="{document}"'), *LIST)["results"]
    assert entry["slug"] is None and entry["url"] == "https://" + cli.HOST + document
    mismatch = shared.replace('title="3924"', 'title="9999"')
    partial = invoke(0, mismatch, *LIST)
    assert partial["results"] == [first] and partial["meta"]["partial"]
    assert partial["meta"]["skipped_count"] == 1 and "3924" in partial["meta"]["skipped"][0]
    invoke(6, mismatch, *LIST, "--query", "3924")


def check_optional_fields():
    decision = "<p><span>Decision:</span><span><strong>Not Upheld</strong></span></p>"
    blank, = invoke(0, F["detail"].replace("Not Upheld", ""), *SHOW)["results"]
    assert blank["decision_label"] is None
    detail = F["detail"].replace(decision, "")
    case, = invoke(0, detail, *SHOW)["results"]
    assert case["decision_label"] is None and case["publications"] == ["Radio NZ"]
    assert case["case_number"] == "3923" and case["meeting_label"] == "30 November 2026"
    for field in ("Publication", "Council Meeting"):
        start = detail.index(f"<p><span>{field}:")
        detail = detail[:start] + detail[detail.index("</p>", start) + 4:]
    case, = invoke(0, detail, *SHOW)["results"]
    assert case["meeting_label"] is None and case["publications"] == []


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    nav = F["nav"].split("</a>", 1)[0].replace('class="button "', 'class="button current"') + "</a>"
    blank = nav + F["head"] + "</ul>" + nav + "</html>"
    empty = invoke(0, blank, "list", "--query", "test")
    following = "<a rel='next' href='/rulings/?index=100'>More</a></html>"
    for bad in (blank.replace("</ul>", "Unable to load rulings</ul>"), blank.replace("</html>", "<tr></html>"),
                blank.replace("</html>", following), "<div hidden>" + blank.replace("</html>", "</div></html>")):
        invoke(6, bad, "list")
    invoke(6, INDEX.replace("</html>", following), *LIST)
    assert empty["results"] == [] and empty["meta"]["paging_complete"] and "no rulings" in empty["meta"]["warning"]
    check_archive_links()
    check_optional_fields()
    invoke(2, INDEX, *LIST, "--query", "unlisted")
    invoke(2, INDEX, "list", "--page", "2")
    invoke(2, INDEX, "show", "../invalid")
    invoke(6, INDEX, "list")
    for bad in ("", INDEX[:-15], INDEX.replace("Ruling Name", "Subject"), INDEX.replace(F["row"], ""),
                INDEX.replace("index=100", "index=200"), INDEX.replace("current", "")):
        invoke(6, bad, *LIST)
    for bad in ("<h1>Earlier case</h1></html>", F["detail"].replace("Decision:", "Verdict:"),
                F["detail"].replace("3923", "")):
        invoke(6, bad, *SHOW)
    invoke(4, cli.nzfetch.Blocked("403"), *SHOW)
    invoke(5, cli.nzfetch.FetchError("unavailable"), *LIST)
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"), *LIST)
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] page markers, numbers, historical labels, header outcomes and errors")
    return 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    raise SystemExit(main())
