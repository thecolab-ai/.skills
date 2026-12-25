#!/usr/bin/env python3
"""Check date bounds, island and box association without network calls."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    page = (ROOT / "tests/fixtures/contents.html").read_text()
    label = "Thursday 24th December"

    def run(args="", code=0, source=page):
        out = io.StringIO()
        with patch.object(cli, "today", return_value=date(2026, 12, 24)), \
                patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
            actual = cli.main(["north", *args.split(), "--json"])
        result = json.loads(out.getvalue())
        meta = result["meta"]
        assert actual == code, result
        assert meta["retrieved_at"].endswith("Z") and meta["publisher"] and meta["licence"]
        assert meta["source_url"].startswith(cli.ROOT)
        if code:
            assert not result["results"] and result["error"]["code"] == code
            return result["error"]
        assert meta["latest_data"] == label and meta["time_zone"] == "Pacific/Auckland"
        assert meta["scanned"] == 9 and meta["paging_complete"]
        assert meta["total"] == len(result["results"]) and "Substitutions" in meta["warning"]
        if source != page:
            assert meta["partial"] and "small mixed" in meta["warning"]
        return result["results"]

    assert len(run()) == 9
    assert run("--size small --type mixed")[0]["items"] == ["First", "Second & third"]
    assert [r["size"] for r in run("--type meat")] == ["small", "large"]
    assert run("--size one")[0]["type"] == "fruit"
    for old in ("First * Second &amp; third", "First *", "box-content-list"):
        partial = page.replace(old, "", 1)
        assert len(run(source=partial)) == 8
        assert run("--type meat", source=partial) == run("--type meat")
        assert "small mixed" in run("--size small --type mixed", 6, partial)["message"]
    run("--size medium --type meat", 2)
    run("--type unknown", 2)
    cli.check_date("Friday 1st January", date(2026, 12, 31))
    assert cli.check_date(label, date(2026, 12, 31)) == -7
    assert cli.check_date("Thursday 7th January", date(2026, 12, 30)) == 8
    assert cli.check_date(label, date(2027, 1, 7)) == -14
    assert cli.check_date(label, date(2027, 1, 31)) == -38
    for old, new in (("North Island", "South Island"), ("Small", "Medium"),
                     ("Veg ONLY Box", "Fruit only Box"), ("</html>", ""),
                     ("</body>", '<a rel="next"></a></body>'),
                     ("</body>", '<!--<script>--><a href="/two">Next</a><!--</script>--></body>'),
                     ("</body>", "<a rel='next' href='?p=2'>More</a></body>"),
                     ("</body>", '<a href="?p=2"><span>Next</span></a></body>'),
                     (label, "Friday 24th December"),
                     (label, "TBC")):
        run(code=6, source=page.replace(old, new, 1))
    run(code=6, source="")
    run(code=4, source=cli.nzfetch.Blocked("challenge"))
    run(code=5, source=cli.nzfetch.FetchError("timeout"))
    limit = cli.nzfetch.RateLimited("HTTP 429", retry_after="20")
    assert run(code=4, source=limit)["retry_after"] == "20"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("island_size_type_date")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
