#!/usr/bin/env python3
"""Verify natural hazards cover, transition and failures."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))["html"]


def check(pages, code=0, args=("excess",), final=cli.BASE):
    out = io.StringIO()
    replies = [(page.encode(), "text/html", final) if isinstance(page, str) else page for page in pages]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"].startswith(cli.BASE)
    if code:
        assert data["results"] == [] and data["error"]["code"] == code and not meta.get("returned")
        return data["error"]
    assert len(data["results"]) == meta["returned"] == 1
    return data


def check_fixtures():
    data = check([PAGE])
    assert "latest_data" not in data["meta"] and data["meta"]["topics"] == 7
    assert "1 July 2024" in " ".join(data["meta"]["insurance_and_transition"])
    assert data["results"][0]["lines"][-1] == "$5,000"
    for topic in cli.TOPICS:
        result = check([PAGE], args=[topic])
        assert result["results"][0]["topic"] == topic
    for a, b in (("fire insurance", "insurance"),
                 ("<li>", "<td>"), ("Limited cover", "Other"),
                 ("<p>Example</p>", ""), ("</html>", ""), ("<p>Example", "<p>"),
                 ("</html>", '<a rel="next"></a></html>')):
        assert a in PAGE
        check([PAGE.replace(a, b, 1)], 6)
    for topic in ("home", "land", "exclusions"):
        selected = check([PAGE], args=[topic])["meta"]
        assert "- Storm or flood (land only)" in selected["covered_hazards"]
        if topic == "home":
            assert selected["cap_and_levy_changes"] == check([PAGE], args=["changes"])["results"][0]["lines"]
    check([PAGE.replace("you’re covered for", "unknown")], 6)
    check([PAGE.replace("don’t cover", "dōnt–cover")], args=["exclusions"])
    check([PAGE], 6, final=cli.BASE + "maintenance")
    partial = PAGE.replace("$50,000", "")
    report = check([partial])["meta"]
    assert report["skipped_count"] == 1 and report["skipped"] == ["land"] and "land" in report["note"]
    check([partial], 6, args=["land"])
    check([PAGE.replace("$150,000", "")], 6, args=["home"])
    check([PAGE.replace("</html>", '<a rel = next>More</a></html>')], 6)
    check([PAGE.replace("$150,000", "$150,00")], 6, args=["home"])
    check([PAGE.replace("$150,000", "$150,000.00")], args=["home"])
    check([PAGE.replace("Storm or flood (land only)", "Storm or flood")], 6, args=["home"])
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(partial.encode(), "", cli.BASE)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["home"]) == 0
    assert all(value in out.getvalue() for value in ("land only", "$150,000", "Skipped 1", "land"))
    check([PAGE.replace("1 July 2024", "1 June 2024")], 6)
    check([""], 6)
    check([], 2, args=["--page", "2"])
    check([], 2, args=["unknown"])
    check([cli.nzfetch.Blocked("blocked")], 4)
    check([cli.nzfetch.FetchError("unavailable")], 5)
    assert check([cli.nzfetch.RateLimited("429", retry_after="45")], 4)["retry_after"] == "45"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("seven topics, transition, amounts and failures")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
