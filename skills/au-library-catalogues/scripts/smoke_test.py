#!/usr/bin/env python3
"""Check listing HTML then one live keyword page."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli


def run(query="moon", library="monash"):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main(["--library", library, "--keywords", query, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return code, data


def fixtures():
    page = (Path(__file__).parents[1] / "tests/fixtures/search.html").read_text()
    with patch.object(cli, "fetch_text", return_value=page) as fetch:
        assert run(" ")[0] == 2 and run(library="unknown")[0] == 2
        fetch.assert_not_called()
        code, result = run()
        assert code == 0 and result["meta"]["partial"] and result["meta"]["total"] == 3
        first, second = result["results"]
        assert first["title"] == "Moon & tide" and first["format"] == "Book"
        assert first["available"] == 0 and first["copies"] == 2
        assert second["available"] is None and second["copies"] is None
        assert run("different")[0] == 6 and run(library="campbelltown")[0] == 6
        reserved = ('<span class="availability-text">Reserved: </span>'
                    '<span class="availability-val">1</span>')
        label = '<span class="availability-text">Available:'
        fetch.return_value = page.replace(label, reserved + label)
        code, result = run()
        assert code == 0 and result["results"][0] == dict(first, reserved=1)
        fetch.return_value = page.replace("</fieldset>", reserved + "</fieldset>", 1)
        assert run()[1]["results"][0] == dict(first, reserved=1)
        for query in ("蒲公英", "おしりたんてい", "해리포터", "ハリーポッター", "日本語の本"):
            fetch.return_value = page.replace("moon", " ".join(query))
            assert run(query)[0] == 0, query
            assert run(query[:-1] + "草")[0] == 6
        for query, echoed in (("三体2", "三 体 2"), ("ドラえもん1", "ド ラ え も ん 1"),
                              ("哈利·波特", "哈 利 · 波 特"), ("해리포터1", "해 리 포 터 1"),
                              ("三体II", "三 体 II"), ("2三体", "2 三 体"), ("三体12", "三 体 12"),
                              ("哈利波特:1", "哈 利 波 特 :1")):
            fetch.return_value = page.replace("moon", echoed)
            assert run(query)[0] == 0, query
        for query, echoed in (("三体2", "三 体 3"), ("哈利·波特", "哈 利 波 特"),
                              ("三体Moon", "三 体 Mo on"), ("三体12", "三 体 1 2")):
            fetch.return_value = page.replace("moon", echoed)
            assert run(query)[0] == 6, query
        fetch.return_value = page.replace("moon", "mo on")
        assert run("moon")[0] == 6
        for bad in (page.replace("Copies:", "Available:"), page.replace("Copies:", "Holds:"),
                    page.replace("record 2:", "record 1:"), page.replace(">0<", ">5<")):
            fetch.return_value = bad
            code, result = run()
            assert code == 0 and result["meta"]["skipped_count"] == 1 and len(result["results"]) == 1
        for bad in ("", page[:-10], page.replace("Showing 1 - 2", "Showing 2 - 3"),
                    page.replace("searchCount = 3", "searchCount = 4")):
            fetch.return_value = bad
            assert run()[0] == 6
        fetch.return_value = '<title>Result | Monash Public Library Service</title>did not find any records'
        assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="30")
        assert run()[1]["error"]["retry_after"] == "30"
        fetch.side_effect = cli.nzfetch.Blocked("403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture counts, digital unknowns, duplicates, partial pages and errors")
    code, data = run("the dry jane harper")
    if code in (4, 5):
        print("[SKIP] live", data["error"]["message"])
    else:
        assert code == 0, data.get("error")
        assert len(data["results"]) <= data["meta"]["total"]
        assert data["results"] or (data["meta"]["total"] == 0 and "No records listed" in data["meta"]["warning"])
        assert all(r["title"] and r["format"] for r in data["results"])
        print("[PASS] live Monash keyword page", data["meta"]["returned"], "of", data["meta"]["total"])
