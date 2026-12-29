#!/usr/bin/env python3
"""Test rank, date, song and source checks offline."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
# Keep only one actual track and fill the other nine positions with test data.
ROWS = F["row"] + "".join(F["row"].replace(">1<", f">{n}<").replace("Flowers", f"Test {n}")
                          for n in range(2, 11))
PAGE = F["heading"] + F["table"] + ROWS + "</tbody></table></html>"
ARCHIVE = (PAGE.replace('<h2 class="block-title">', '<h1 id="page-title" class="title">')
           .replace("</h2>", "</h1>").replace("This wk", "").replace("NZ Artist", "NZ Artist?"))


def invoke(code, response, *args):
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch, redirect_stdout(io.StringIO()) as out:
        if isinstance(response, Exception):
            fetch.side_effect = response
        else:
            fetch.side_effect = lambda url, **kw: (response.encode(), "text/html", url)
        result = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert result == code, data
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://95bfm.com/")
    if code:
        assert data["error"]["code"] == code and data["results"] == []
    return data


def check_fixture():
    data = invoke(0, PAGE, "--query", "FLOWERS")
    assert data["meta"]["total"] == 10 and data["meta"]["latest_data"] == "2026-12-16"
    row, = data["results"]
    assert row == dict(rank=1, artist="Echomatica", title="Flowers", last_week_label="-", nz_artist_mark="✓")
    dated = invoke(0, ARCHIVE.replace("✓", "", 1), "--date", "2026-12-16")
    assert dated["results"][0]["nz_artist_mark"] is None
    assert dated["meta"]["source_url"].endswith("wednesday-16-december-2026")


def main():
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    check_fixture()
    old = invoke(0, PAGE.replace("16 December 2026", "15 December 2010"))
    assert old["meta"]["stale"] and "Older" in old["meta"]["warning"]
    invoke(2, PAGE, "--date", "2025-02-29")
    invoke(2, PAGE, "--query", "absent")
    invoke(2, PAGE, "--query", " ")
    invoke(2, PAGE, "--page", "2")
    invoke(6, ARCHIVE, "--date", "2026-12-09")
    invoke(6, PAGE.replace("</html>", "<a rel='next' href='?page=2'>More</a></html>"))
    for hidden in ("<!--{}-->", "<script>{}</script>"):
        invoke(6, PAGE.replace(F["row"], hidden.format(F["row"])), "--artist", "Echomatica")
    for bad in ("", PAGE[:-8], PAGE.replace("Wednesday", "Monday"), PAGE.replace("Artist", "Band"),
                PAGE.replace(">-<", ">11<"), PAGE.replace(F["row"], ""), PAGE+'<a rel="next">'):
        invoke(6, bad)
    for old, new in ((">5<", ">4<"), ("Test 5", "Test 3"), ("Test 5", "")):
        partial = invoke(0, PAGE.replace(old, new))
        assert [r["rank"] for r in partial["results"]] == [1, 2, 3, 4, 6, 7, 8, 9, 10]
        assert partial["meta"]["skipped_positions"] == [5] and partial["meta"]["skipped_count"] == 1
        assert "Skipped 1" in partial["meta"]["warning"] and partial["meta"]["total"] == 10
    broken = PAGE.replace("views-field-title", "unexpected", 1)
    assert invoke(0, broken, "--query", "Test 3")["meta"]["skipped_positions"] == [1]
    invoke(6, broken, "--query", "Flowers")
    named = PAGE.replace("Echomatica", "MĀ", 1)
    assert len(invoke(0, named, "--query", "ma")["results"]) == 10
    assert [r["rank"] for r in invoke(0, named, "--artist", "‘Ma’")["results"]] == [1]
    invoke(2, named, "--artist", "’")
    invoke(2, named, "--artist", "MĀ", "--query", "Flowers")
    invoke(4, cli.nzfetch.Blocked("403"))
    invoke(5, cli.nzfetch.FetchError("unavailable"))
    limited = invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="120"))
    assert limited["error"]["retry_after"] == "120"
    print("[PASS] filters, integrity, date warning and unavailable responses")
    return 0


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
