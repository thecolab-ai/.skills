#!/usr/bin/env python3
"""Offline Oderings grid and command checks."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import check_fixture


def run(source, code, *args, final=cli.URL):
    reply = (source.encode(), "text/html", final) if isinstance(source, str) else source
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(io.StringIO()) as out:
        assert cli.main([*args, "--json"]) == code
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["results"] == [] and doc["error"]["code"] == code
    return doc


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    if not report["ok"]:
        return 1
    page = check_fixture()
    import re
    blank = re.sub("<li .*?</li>", "", page, flags=re.S)
    run(blank, 6)
    run(page.replace("</html>", "<link rel=next></html>"), 6)
    run(blank.replace("</html>", "<a rel='next'>Next</a></html>"), 6)
    run(page, 6, final=cli.BASE)
    run(page, 0, final=cli.URL + "/")
    filtered = run(page, 0, "LIME")
    assert filtered["meta"]["grid_count"] == 2 and filtered["meta"]["returned"] == 1
    assert filtered["results"][0]["previous_nzd"] == "27.99"
    assert filtered["meta"]["partial"] and not filtered["meta"]["paging_complete"]
    run(page, 2, "   ")
    run(page, 2, "no-such-product")
    run(page, 2, "--bad-option")
    for broken in ("", page[:-10], page.replace("OSPTPP>", "changed>").replace("OSPTPP ", "changed "),
                   page.replace("Price", "Quantity"), page.replace("NZ", "AU")):
        run(broken, 6)
    for partial in (page.replace("27.99", "TBC"), page.replace("OSPTPS>", "changed>"),
                    page.replace("__I.655494", "__I.101"), page.replace("lime-", "lime/")):
        result = run(partial, 0)
        assert result["meta"]["skipped_count"] == 1 and result["results"][0]["item_number"] == "273119"
        run(partial, 6, "lime")
    dup = page.replace("</ul>", page[page.index("<li id=655494"):page.index("</ul>")] + "</ul>")
    assert run(dup, 0)["meta"]["skipped_count"] == 2
    run(cli.nzfetch.FetchError("timeout"), 5)
    run(cli.nzfetch.Blocked("blocked"), 4)
    limited = run(cli.nzfetch.RateLimited("HTTP 429", retry_after="60"), 4)
    assert limited["error"]["retry_after"] == "60"
    print("[PASS] grid, filter, malformed, duplicate, unavailable and rate-limited responses")
    return 0


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawkes Bay 2026-27") == plain("Hawke’s Bāy 2026–27")
    assert plain("Turkiye") == plain("Türkiye") and not plain(" ’ ")
    raise SystemExit(main())
