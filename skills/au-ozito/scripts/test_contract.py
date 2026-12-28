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
    with patch.object(cli, "fetch") as fetch, patch.object(cli, "MIN_MODELS", 1):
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
        for key in ("</html>", "Technical details", "tr-even", "canonical", "PXLMB-370", "3001081-oz"):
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
        code, doc = run(ITEM)
        assert not code and doc["meta"]["skipped"] == ["Specification 2 (Duty Cycle)"]
        assert [r["value"] for r in doc["results"][:2]] == ["20% @ 100A", "100% @ 45A"]
        fetch.side_effect = [INDEX, MAP, PAGE.replace("370mm", "")]
        code, doc = run(ITEM)
        assert not code and doc["meta"]["skipped_count"] == 1
        assert doc["results"][0]["label"] == "Suits model"
        fetch.side_effect = [INDEX, MAP, PAGE.replace('class="bold"', 'class="other"')]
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


def check_model_details():
    warranty = ('<div class="information__content -standard-list"><ul><li>Feature</li>'
                '<li>Warranty Information: Tool – 5 years</li><li>Warranty Information: Battery – 3 years</li>'
                '</ul></div>')
    grinder = (PAGE.replace("Length", "Max. cutting depth").replace("370mm", "28000 mm")
               .replace("Suits model", "Max. disc diameter").replace("PXLMTK-4182, PXBTMK-2438", "115 mm")
               .replace("</html>", warranty + "</html>"))
    with patch.object(cli, "fetch") as fetch, patch.object(cli, "MIN_MODELS", 1):
        for model in ("‘pxlmb–370’", "PXLMB 370", "PXLMB – 370"):
            fetch.side_effect = [INDEX, MAP, grinder]
            code, doc = run(model)
            meta = doc["meta"]
            assert not code and meta["model"] == ITEM and "cutting depth" in meta["warnings"][0]
            assert meta["warranty_labels"] == ["Warranty Information: Tool – 5 years",
                                                "Warranty Information: Battery – 3 years"]
        fetch.side_effect = [INDEX, MAP, grinder.replace("28000 mm", "28 mm")]
        assert run(ITEM)[1]["meta"]["warnings"] == []
        fetch.side_effect = [INDEX, MAP]
        assert run("PXLMB–", "--list")[1]["meta"]["prefix"] == "PXLMB-"
        entries = MAP[MAP.index("<url>"):MAP.index("</url>") + 6]
        for duplicate in (entries.replace("2026", "2099") + entries, entries + entries.replace("2026", "2099")):
            fetch.side_effect = [INDEX, MAP.replace(entries, duplicate)]
            assert run("PX", "--list")[0] == 6
        with patch.object(cli, "MIN_MODELS", 3):
            fetch.side_effect = [INDEX, MAP.replace(entries, "<url/><url/>" + entries)]
            assert run("PX", "--list")[0] == 6
        fetch.side_effect = [INDEX, MAP, PAGE.replace("tr-odd", "tr-odd highlighted")]
        code, doc = run(ITEM)
        assert code == 0 and doc["meta"]["total"] == 2
        mixed = MAP.replace(entries, "<url/>" + entries.replace("370/", "300/").replace("2026", "2099") + entries)
        fetch.side_effect = [INDEX, mixed]
        code, doc = run("PXLMB", "--list")
        assert not code and doc["meta"]["skipped"] == ["Sitemap row 1", "PXLMB-300"]
        assert doc["meta"]["skipped_count"] == 2 and doc["results"][0]["model"] == ITEM
        for args in (["PXLMB-300"], ["missing", "--list"]):
            fetch.side_effect = [INDEX, mixed]
            assert run(*args)[0] == 6
        downloads = ('<div id="downloads"><h2>Related downloads</h2>'
                     '<div class="download__download "><a href="/file"></a></div>'
                     '<div class="download__download "><a href="/file">Manual</a></div>'
                     '</div><div class="section-row"></div>')
        fetch.side_effect = [INDEX, mixed, PAGE.replace("</html>", downloads + "</html>")]
        code, doc = run(ITEM)
        assert not code and doc["meta"]["download_labels"] == ["Manual"]
        assert doc["meta"]["skipped_count"] == 3 and "Download 1" in doc["meta"]["note"]


def check_redirects():
    replies = [(INDEX.encode(), "application/xml", cli.INDEX), (MAP.encode(), "application/xml", cli.INDEX)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), patch.object(cli, "MIN_MODELS", 1):
        assert run(ITEM)[0] == 6


if __name__ == "__main__":
    check_redirects()
    check_model_details()
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        fixture_checks()
        hostile_checks()
        result["checks"].extend(["model index", "dimensions", "failures"])
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
