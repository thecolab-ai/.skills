#!/usr/bin/env python3
"""Offline checks for region selector and category grids and errors."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import BODY, SELECTOR, fixture


def invoke(code, args=(), body=BODY, error=None):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_text", side_effect=error or [SELECTOR, body]):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    payload = json.loads(out.getvalue())
    assert payload["meta"]["retrieved_at"].endswith("Z") and payload["meta"]["publisher"] == cli.OWNER
    assert payload["meta"]["source_url"].startswith(cli.URL)
    if code:
        assert payload["error"]["code"] == code and not payload["results"]
    return payload


def check():
    import re
    page = re.sub(r"<a .*?</a>", "", BODY).replace("2<!--", "0<!--")
    empty = invoke(0, ["--region", "Northland"], body=page)
    assert empty["results"] == [] and "No facilities listed" in empty["meta"]["notice"]
    for old, new in (("</section>", "<p>Unable to load facility results</p></section>"),
                     ("Search Results</p>", "Search Results</p><p>Service unavailable</p>"),
                     ("</section>", "<div></section>"), ("<main ", "<main hidden "), ("<main", "<!-- <main"),
                     ("<main ", "<template><main "), ("<main", "<details><main"), ("<div><section>", "<div hidden/><section>"),
                     ("<body>", "<body><style>main p {display: none}</style>"),
                     ("Search Results</p>", "Search Results</p><p>The search is still loading</p>"),
                     ("</main>", '<button data-href="?page=2">Next</button></main>'),
                     ("<h1>", "<h1 hidden>"), ("Results</p>", "Results</p><p>3 results found</p>"), ("</html>", ""), ("</html>", "<a class='next page-numbers' href='?p=2'>2</a></html>"),
                     ("</html>", '<a href="?p=2">Next</a></html>')):
        assert old in page
        invoke(6, ["--region", "Northland"], body=page.replace(old, new, 1))
        if "p=2" in new:
            invoke(6, ["--region", "Northland"], body=BODY.replace(old, new, 1))
    invoke(6, ["--region", "Northland"], body=BODY.replace("</main>", "<p>Unable to load more listings</p></main>"))
    from contract_test import assert_empty_text
    with patch.object(cli, "run", return_value=empty):
        assert_empty_text(cli.main, [], "Current maternity service availability is unknown")
    fixture()
    args = ["--region", "Nōrthland"]
    result = invoke(0, args)
    assert result["meta"]["source_url"].endswith("/17") and result["meta"]["total"] == 2
    assert invoke(0)["meta"]["paging_complete"]
    invoke(2, ["--region", "unknown"])
    invoke(2, ["--page", "2"])
    for old, new in (("Hospitals", "Missing"), ("</html>", ""), ("2<!--", "1<!--"),
                     ("Northland", "Auckland"), ("text-sm", "other"), ("<h2>Hospitals</h2>", ""),
                     ("kaitaia-hospital", "whangarei-hospital")):
        invoke(6, args, BODY.replace(old, new))
    invoke(6, args, "")
    for bad in ("", SELECTOR.replace("</html>", '<a href="?p=2">Next</a></html>'), SELECTOR.replace("37", "17"), SELECTOR.replace("submitOnSelect", "unknown")):
        with patch.object(cli.nzfetch, "fetch_text", return_value=bad):
            assert cli.run([])["error"]["code"] == 6
    invoke(4, error=cli.nzfetch.Blocked("refused"))
    limited = invoke(4, error=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    check()
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
