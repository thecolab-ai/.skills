#!/usr/bin/env python3
"""Check historical award boundaries and row direction offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    source = (ROOT / "tests/fixtures/awards.html").read_text(encoding="utf-8")

    def run(args=(), code=0, page=source, final=cli.SOURCE, skipped=None):
        output = io.StringIO()
        reply = (page.encode(), "text/html", final) if isinstance(page, str) else page
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), \
                patch.object(cli, "MEDALS", {"Gold Winners": 1}), \
                patch.object(cli, "CATEGORIES", {"Artisan Award": 1, cli.TALENT: 1}), redirect_stdout(output):
            actual = cli.main([*args, "--json"])
        data = json.loads(output.getvalue())
        assert actual == code, data
        info = data["meta"]
        assert info["source_url"] == cli.SOURCE and info["retrieved_at"].endswith("Z")
        if code:
            assert not data["results"] and data["error"]["code"] == code
            return data["error"]
        assert info["total"] == len(data["results"]) and info["listed"] == 4
        assert info["paging_complete"] and info["latest_data"] == "2026"
        assert info["partial"] == bool(skipped)
        assert info["skipped_count"] == len(info["skipped"]) == int(bool(skipped))
        if skipped:
            assert skipped in info["skipped"][0]["name"] and len(data["results"]) == 3
        return data["results"]

    top, gold, artisan, talent = run()
    assert top["entry"] == gold["entry"] == "Sample Sauce" and gold["category"] is None
    assert run(["--award", "gold", "--search", "kitchen"]) == [gold]
    assert run(["--category", "artisan", "--search", "JALAPENO"]) == [artisan]
    assert artisan["entry"] == "Sample Sauce – Jalapeño & Soy"
    assert artisan["category_sponsor"] == "Example" and gold["category_sponsor"] is None
    assert run(["--search", "jalapeno and soy"]) == [artisan]
    with patch.object(cli, "TALENT", "Health & Wellbeing Award"):
        category_page = source.replace("Emerging Talent: Food Science and Technology", "Health &amp; Wellbeing Award")
        assert run(["--category", "Health and Wellbeing"], page=category_page)[0]["category"] == cli.TALENT
    assert len(run(["--search", "Sample Sauce"], page=source.replace("Sample Sauce", "Sample® Sauce"))) == 3
    run(["--search", "®"], 2)
    marked = source.replace("Sample Sauce", "Sample® Sauce", 1)
    assert run(["--search", "®"], page=marked)[0]["entry"] == "Sample® Sauce"
    assert run(["--search", "&"], page=source.replace("Example Company", "Island Company")) == [artisan]
    run(code=6, page=source.replace("Sponsored by Example", "Sponsored by Ex�ample"))
    run(code=6, page=source.replace("</html>", "<a rel='next'>Next</a></html>"))
    run(code=6, final=cli.SOURCE + "?other=1")
    run(code=6, final=cli.SOURCE.replace("2026", "2025"))
    for old, new, name in (("image-subtitle ", "image-title ", "Sample Sauce"),
                           ("Test Kitchen", "", "Sample Sauce"),
                           (" – Example", " Example", "Example Entrant"),
                           ("Jalapeño", "Jalap�no", "Test Kitchen")):
        run(page=source.replace(old, new, 1), skipped=name)
    run(["--award", "gold"], 6, page=source.replace("image-subtitle ", "image-title "))
    assert talent["entry"] == "Example Entrant" and talent["organisation"] == "Example Company"
    for args in (["--award", "unknown"], ["--category", "missing"], ["--search", " "],
                 ["--search", "unknown"], ["--category", "artisan", "--award", "gold"]):
        run(args, 2)
    for old, new in (("2026", "2025"), ("</html>", ""), ("Gold Winners", "Silver Recipients"),
                     ("image-title-wrapper", "unknown"), ("Artisan Award", "New"),
                     ("<p><strong>Example", "<span><strong>Example"),
                     ("</html>", '<a rel="next">Next</a></html>')):
        run(code=6, page=source.replace(old, new, 1))
    run(code=6, page="")
    run(code=4, page=cli.nzfetch.Blocked("challenge"))
    run(code=5, page=cli.nzfetch.FetchError("timeout"))
    assert run(code=4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))["retry_after"] == "25"


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    report["checks"].append("award_sections")
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
