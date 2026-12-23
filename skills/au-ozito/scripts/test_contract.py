#!/usr/bin/env python3
"""Offline Ozito product checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import INDEX, MAP, ITEM, PAGE, fixture_checks, run

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def hostile_checks():
    with patch.object(cli.nzfetch, "fetch_text") as fetch, patch.object(cli, "MIN_MODELS", 1):
        for args in ([""], ["../" + ITEM], [ITEM, "--page", "2"]):
            assert run(*args)[0] == 2
        fetch.assert_not_called()
        fetch.side_effect = [INDEX, MAP]
        assert run("unknown")[0] == 2
        fetch.side_effect = [INDEX, MAP]
        code, doc = run("px", "--list")
        assert not code and doc["results"][0]["model"] == ITEM and doc["meta"]["indexed"] == 1
        for bad in ("", MAP[:-20], MAP.replace("2026", "2099"), MAP.replace("lastmod", "date")):
            fetch.side_effect = [INDEX, bad]
            assert run(ITEM)[0] == 6
        for key in ("</html>", "Technical details", "tr-even", "canonical", "PXLMB-370", "3001081-oz", "370mm"):
            fetch.side_effect = [INDEX, MAP, PAGE.replace(key, "", 1)]
            assert run(ITEM)[0] == 6, key
        rows = "".join(
            '<div class="-show tr tr-odd"><div class="td"><span class="bold">Duty Cycle</span></div>'
            f'<div class="td"><span>{value}</span></div></div>'
            for value in ("20% @ 100A", "60% @ 58A", "100% @ 45A"))
        repeated = PAGE.replace("<h2>Technical details</h2>", "<h2>Technical details</h2>" + rows)
        fetch.side_effect = [INDEX, MAP, repeated]
        code, doc = run(ITEM)
        assert not code and doc["meta"]["total"] == 5
        assert [r["value"] for r in doc["results"] if r["label"] == "Duty Cycle"] == [
            "20% @ 100A", "60% @ 58A", "100% @ 45A"]
        fetch.side_effect = [INDEX, MAP, repeated.replace("60% @ 58A", " ")]
        assert run(ITEM)[0] == 6
        extra = ('<div id="downloads"><h2>Related downloads</h2><div class="download__download ">'
                 '<a href="/file">Manual (PDF)</a></div></div><div class="section-row"></div>')
        fetch.side_effect = [INDEX, MAP, PAGE.replace("37mm", "370mm").replace("</html>", extra + "</html>")]
        code, doc = run(ITEM)
        assert not code and not doc["meta"]["warnings"] and doc["meta"]["download_labels"] == ["Manual (PDF)"]
        missing = cli.nzfetch.UnexpectedReply("HTTP 404")
        missing.status = 404
        for args in ([ITEM], ["PX", "--list"]):
            for responses in ([missing], [INDEX, missing]):
                fetch.side_effect = responses
                code, doc = run(*args)
                assert code == 5 and "sitemap unavailable" in doc["error"]["message"]
                assert doc["meta"]["source_url"].startswith(cli.INDEX)
        fetch.side_effect = [INDEX, MAP, missing]
        code, doc = run(ITEM)
        assert code == 2 and "product page" in doc["error"]["message"]
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
        code, doc = run(ITEM)
        assert code == 4 and doc["error"]["retry_after"] == "120"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run(ITEM)[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run(ITEM)[0] == 5


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["model index", "dimensions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
