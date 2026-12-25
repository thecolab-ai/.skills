#!/usr/bin/env python3
"""Verify programme lists, publication dates and poster matches."""
import io
from datetime import datetime, timezone
import json
import re
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def page(shows):
    stream = json.dumps({"shows": shows}, separators=(",", ":"))
    scripts = "".join("<script>self.__next_f.push(" + json.dumps([1, chunk]) + ")</script>"
                      for chunk in (stream[:31], stream[31:]))
    return F["markup"] + scripts + "</html>"


PAGE = page(F["shows"])


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", url)
        with patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            result = cli.main(["advanced", *args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    assert all(show["slug"].startswith("fixture-") for show in F["shows"])
    data = invoke(0, PAGE, "--query", "fixture ma’ori")
    assert data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    row, = data["results"]
    assert row["url"].endswith("/show/fixture-maori-two") and row["title"] == "Fixture Māori Two"
    assert row["catalogue_published"] == data["meta"]["latest_data"] == "2025-02-01T00:00:00.000Z"


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    assert "availability unknown" in invoke(0, PAGE)["meta"]["warning"]
    assert cli.lookup(["other"])["error"]["code"] == 2
    invoke(2, PAGE, "--query", "absent")
    invoke(2, PAGE, "--query", " ")
    invoke(2, PAGE, "--page", "2")
    first, second = F["shows"]
    for change in (dict(unpublishDate="2025-01-01T00:00:00Z"), dict(active=False),
                   dict(publishDate="2099-01-01T00:00:00Z"), dict(publishDate=None)):
        partial = page([first, dict(second, **change)])
        data = invoke(0, partial, "--query", "fixture one")
        assert data["meta"]["partial"] and data["meta"]["total"] == 2
        assert data["meta"]["skipped_count"] == 1 and data["meta"]["skipped"] == [second["title"]]
        assert [row["title"] for row in data["results"]] == [first["title"]]
        assert "Partial" in invoke(6, partial, "--query", "two")["error"]["message"]
    blank = page([]).replace("</html>", "")
    blank = re.sub(r'<a href="/show/[^"]+"><picture>.*?</a>', "", blank, flags=re.S) + "</html>"
    assert "does not say" in invoke(6, blank, "--query", "two")["error"]["message"]
    following = "<a class='next' href='?page=2'>&gt;</a></html>"
    for bad in (blank, blank.replace("</html>", following), PAGE.replace("</html>", following),
                PAGE.replace("</html>", "<p>Unable to load more shows</p></html>"),
                blank.replace("</html>", "<p>Unable to load shows.</p></html>")):
        invoke(6, bad)
    for bad in ("", PAGE[:-8], PAGE.replace("/show/fixture-one", "/show/other"), PAGE.replace("publishDate", "date"),
                PAGE.replace("2025-", "2099-"), PAGE.replace("true", "false"),
                PAGE.replace("advanced-reo", "beginner-reo"), PAGE + '<a rel="next">', page(F["shows"][::-1]),
                page([]), page(F["shows"][:1]), PAGE.replace("<picture>", "")):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
