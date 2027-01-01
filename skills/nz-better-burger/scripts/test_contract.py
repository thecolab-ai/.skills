#!/usr/bin/env python3
"""Exercise branch boundaries, missing phones and trading hours offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/locations.html").read_text(encoding="utf-8")

    def run(query="Sample", code=0, page=source):
        output = io.StringIO()
        with patch.object(cli, "fetch_reply", side_effect=[page]), redirect_stdout(output):
            actual = cli.main([query, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == 2
        assert info["paging_complete"] and info["latest_data"] is None and info["warning"]
        return data["results"]

    empty = source.split("<h3")[0] + "</body></html>"
    run(code=6, page=empty)
    hidden = source.replace("</h1>", "</h1><!--").replace("</body>", "--></body>")
    run(code=6, page=hidden)
    run(code=6, page=empty.replace("</body>", "Unavailable</body>"))
    run(code=6, page=source.replace("h3", "h4"))
    run(code=6, page=empty.replace("</html>", "<a rel='next'>Next</a></html>"))
    first, second = run()
    assert run(page=source.replace("<body>", "<body><iframe></iframe>")) == [first, second]
    assert first["hours_text"] == "OPEN 7 DAYS 11am – late"
    assert first["phone"] == "+64 0 000 0000" and "A & B" in first["address"]
    assert run("taone") == [second] and second["phone"] is None
    assert "after security" in second["address"] and second["hours_text"].endswith("8-8.30pm")
    assert run("after security Taone") == [second]
    run(",", 2)
    for final, code in ((cli.SOURCE.rstrip("/") + "#locations", 0), ("https://" + cli.HOST + "/", 6)):
        with patch.object(
                cli.nzfetch, "fetch_bytes", return_value=(source.encode(), "text/html", final)):
            assert cli.lookup(["Sample"]).get("error", {}).get("code", 0) == code
    run("unknown", 2)
    run(" ", 2)
    for old, new in (("Sample Town", "<del>Sample Town</del>"), ("<h3 class", "<h3 hidden class"),
                     ("11am", "29am"), ("late", "9:95pm"), ("late", "<span hidden>late</span>"),
                     ("late", '<span style="display:none">late</span>')):
        assert run(page=source.replace(old, new, 1)) == [second]
    orphan = source.split("</h3>", 1)[0] + "</h3><h4>Sample Terminal</h4>" + source.rsplit("</h3>", 1)[1]
    run("Town", 6, orphan)
    run(code=6, page=source.replace("</html>", "<a rel = 'next'>Next</a></html>"))
    for old, new in (("<iframe", "<other"), ("7 DAYS", "6 DAYS"), ("late", "closed"),
                     ("late", "<s>late</s>"), ("late", "�"), ("</iframe>", "")):
        page = source.replace(old, new, 1)
        assert run(page=page) == [second]
        with patch.object(cli, "fetch_reply", return_value=page):
            meta = cli.lookup(["Sample"])["meta"]
            assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"] == ["card 1 Sample Town"]
            with redirect_stdout(io.StringIO()) as out:
                assert cli.main(["Sample"]) == 0
            assert "Partial. Skipped 1 card 1 Sample Town" in out.getvalue()
        assert "Sample Town" in run("Town", 6, page)["message"]
    assert run(page=source.replace("<h3>", "<h4>")) == [first]
    assert run(page=source.replace("</h3>", "", 1)) == [second]
    with patch.object(cli, "fetch_reply", return_value=source.replace("<h3>", "<h4>")):
        assert cli.lookup(["Sample"])["meta"]["skipped"] == ["missing branch heading 1"]
    for old, new in (("</html>", ""), ("2026-12-11", "2026-12-10"),
                     ("Sample Town", "Sample Terminal"), ("</html>", '<a rel="next">Next</a></html>')):
        run(code=6, page=source.replace(old, new, 1))
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("location_cards")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
