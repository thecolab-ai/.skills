#!/usr/bin/env python3
"""Offline ABC Just In checks."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, NOW, fixture, page


def invoke(code=0, phrase=None, content=None, error=None, final=cli.URL):
    source = page(SAMPLE) if content is None else content
    out = io.StringIO()
    args = ["--json"] if phrase is None else ["--search", phrase, "--json"]
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock, redirect_stdout(out), patch.object(
            cli.nzfetch, "fetch_bytes", return_value=(source.encode(), "text/html", final), side_effect=error):
        clock.now.return_value = NOW
        assert cli.main(args) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"] == cli.URL and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def checks():
    fixture()
    block = deepcopy(SAMPLE)
    story = block["collection"][1]
    story.update(title="El Niño in Tāmaki", link="/news/2026-12-23/el-ni%C3%B1o/102")
    row, = invoke(phrase="tamaki", content=page(block))["results"]
    assert row["url"] == cli.BASE + story["link"]
    for slug in ("%2e%2e", "%2F", "%FF", "el-ni%ZZo"):
        story["link"] = "/news/2026-12-23/" + slug + "/102"
        invoke(6, "tamaki", page(block))
    for phrase in ("RETAIL  Industry", "rail", "explainer", "other"):
        assert invoke(phrase=phrase)["meta"]["returned"] == 1
    invoke(2, " ")
    invoke(2, "no such headline")
    for bad in ("", page(SAMPLE)[:-8], page({}), page(SAMPLE).replace("Just In", "Archives"),
                page(SAMPLE).replace("2026-", "2027-")):
        invoke(6, content=bad)
    assert "over 24 hours" in invoke(content=page(SAMPLE).replace("2026-", "2024-"))["meta"]["note"]
    for field in ({"offset": 3}, {"size": 4}, {"total": 0}):
        invoke(6, content=page(dict(SAMPLE, pagination=dict(SAMPLE["pagination"], **field))))
    for field, value in (("id", []), ("link", "https://example.org/102"), ("title", ""), ("tags", [None]),
                         ("dates", {}), ("dates", {"firstPublished": "2026-12-23", "lastUpdated": "TBC"})):
        block = deepcopy(SAMPLE)
        block["collection"][1][field] = value
        m = invoke(content=page(block))["meta"]
        assert m["partial"] and m["returned"] == 2 and m["skipped_count"] == 1
        invoke(6, "rail", page(block))
    block = deepcopy(SAMPLE)
    block["collection"][0] = block["collection"][1]
    assert invoke(content=page(block))["meta"]["skipped_count"] == 2
    invoke(4, error=cli.nzfetch.Blocked("403"))
    assert invoke(4, error=cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"
    invoke(5, error=cli.nzfetch.FetchError("timeout"))


def check_empty():
    empty = dict(SAMPLE, collection=[], pagination=dict(SAMPLE["pagination"], total=0))
    doc = invoke(content=page(empty))
    assert doc["results"] == [] and "No headlines listed" in doc["meta"]["note"]
    invoke(6, content=page(dict(empty, error="outage")))
    invoke(6, content=page(empty).replace('"props":', '"error":"outage","props":', 1))
    for extra in ("<article>Other story</article>", "Service unavailable", '<a rel="next">Older</a>'):
        invoke(6, content=page(empty).replace("</html>", extra + "</html>"))
    invoke(6, final=cli.BASE + "/news")
    invoke(6, content=page(dict(SAMPLE, collection=[])))


if __name__ == "__main__":
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(Path(__file__).resolve().parents[1])
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
