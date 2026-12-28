#!/usr/bin/env python3
"""Verify language, schedule and programme integrity offline."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
PAGE = F["open"] + F["card"] + F["close"]
def invoke(code, response, *args, final=cli.URL):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.return_value = (response.encode(), "text/html", final)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "--language", "tamil", "--day", "Tuesday")
    row, = data["results"]
    assert row["title"] == "Vibe FM 104.6" and row["categories"] == ["Community magazine"]
    assert row["languages"] == ["Tamil", "Malayalam"] and row["notice"] is None
    assert row["slots"] == [{"day": "Monday", "time": "7:30am"}, {"day": "Tuesday", "time": "7:00am"}]
    assert data["meta"]["latest_data"] is None and "stale" in data["meta"]["warning"]
    assert data["meta"]["paging_complete"] and data["meta"]["returned"] == data["meta"]["total"] == 1
    empty = PAGE.replace("<span>7:30am MONDAY</span><span>7:00am TUESDAY</span>", F["empty"])
    empty = empty.replace("community-magazine", "").replace("Community magazine", "")
    item, = invoke(0, empty, "--query", "vibe")["results"]
    assert item["notice"] == cli.NONE and not item["slots"] and not item["categories"]
    invoke(2, empty, "--day", "monday")


def check_filters_and_skips():
    second = F["card"].replace("Vibe FM 104.6", "Other Show").replace("/vibe-fm-1046", "/other")
    second = second.replace("Community magazine", "Health").replace("Tamil", "English")
    both = PAGE.replace(F["close"], second + F["close"])
    data = invoke(0, both, "--category", "Cōmmunity–magazine", "--day", "Tue.", "--language", "Tamil")
    assert [r["title"] for r in data["results"]] == ["Vibe FM 104.6"]
    assert len(data["results"][0]["slots"]) == 2 and data["meta"]["day"] == "tuesday"
    assert data["meta"]["available_categories"] == ["Community magazine", "Health"]
    assert invoke(0, both, "--category", "health")["results"][0]["title"] == "Other Show"
    invoke(2, both, "--category", "Health", "--language", "Tamil")
    invoke(2, both, "--category", "Absent")
    invoke(2, both, "--category", " ’ ")
    for field in ("7:30am", "meta__date", "meta__languages", "meta__tag", "excerpt__desc", "excerpt__heading"):
        page = both.replace(second, second.replace(field, "changed"))
        result = invoke(0, page)
        assert [r["title"] for r in result["results"]] == ["Vibe FM 104.6"]
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0]["title"] == "Other Show" and meta["skipped"][0]["reason"]
        for flag, value in (("--query", "Other"), ("--language", "English"), ("--category", "Health")):
            assert invoke(6, page, flag, value)["meta"]["skipped"] == meta["skipped"]
    assert invoke(0, both.replace(second, second * 2))["meta"]["skipped_count"] == 2
    extra = '<h3 class="excerpt__heading"><a href="/ambiguous">Another title</a></h3>'
    ambiguous = both.replace(second, second.replace("</h3>", "</h3>" + extra))
    assert invoke(0, ambiguous)["meta"]["skipped_count"] == 1
    invoke(6, ambiguous, "--query", "Other")
    # A commented-out navigation link must not filter the current directory.
    hidden = '<li class="current"><a href="/programmes/health">Health</a></li>'
    invoke(0, "<!--" + hidden + "-->" + PAGE)
    duplicated_date = second.replace('<li class="meta__date">', '<li class="meta__date"></li><li class="meta__date">')
    broken = both.replace(second, duplicated_date)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(broken.encode(), "text/html", cli.URL)), \
            redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        assert cli.main(["--day", "Tue"]) == 0
    assert "Vibe FM" in out.getvalue() and "Skipped 1 Other Show" in err.getvalue()
    invoke(6, both.replace("excerpt--large", "changed", 1))
    invoke(6, '<li class="current"><a href="/programmes/health">Health</a></li>' + PAGE)


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    check_filters_and_skips()
    for flag, value in (("--day", "tomorrow"), ("--day", "sunday"), ("--language", "unknown"),
                        ("--query", "absent"), ("--query", " "), ("--page", "2")):
        invoke(2, PAGE, flag, value)
    for bad in ("", PAGE[:-8], PAGE.replace("meta__date", "date"), PAGE.replace("meta__tag", "tag"),
                PAGE.replace("7:30am", "14:30pm"), PAGE.replace("MONDAY", "today"), PAGE.replace("Tamil", ""),
                PAGE.replace(F["card"], F["card"] * 2), '<a rel="next">' + PAGE):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] multilingual shows, slots, absent labels, changed directory and unavailable responses")
    return 0



# Search ignores source typography, including embedded entities.
assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke&#8217;s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_empty():
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    # The observed empty response applies only to X. Never report it as the full A–Z.
    assert cli.parse(empty) == []
    invoke(6, empty)
    invoke(6, empty, final=cli.URL + "?l=X")
    for bad in (empty.replace("</section>", "Unavailable</section>"), empty.replace("?l=A", "?l=Z")):
        try:
            cli.parse(bad)
        except ValueError:
            continue
        raise AssertionError("Invalid blank listing accepted")
    invoke(6, F["open"] + F["close"])
    invoke(6, empty.replace('class="current"', ""))
    invoke(0, PAGE, final=cli.URL + "/")
    invoke(6, PAGE, final=cli.URL + "/other")
    invoke(6, empty.replace("</html>", "<a rel='next'>Next</a></html>"))
    invoke(6, PAGE.replace("excerpt--large", "changed"))


if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
