#!/usr/bin/env python3
"""Test the Ministry index and Word document without network access."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, XML, document, fixture
from contract_test import audit_skill


def invoke(code, args=("2027",), page=PAGE, xml=XML, failure=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), patch.object(
            cli.nzfetch, "fetch_bytes", side_effect=[failure or (document(xml), "", "")]), redirect_stdout(out):
        assert cli.main([*args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["retrieved_at"].endswith("Z") and doc["meta"]["source_url"].startswith("https://")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def check():
    fixture()
    assert invoke(0)["meta"]["total"] == 4
    args = ["2027", "--term", "2"]
    assert invoke(0, args)["results"][0]["mid_term_date"] == "2027-06-01"
    for bad in ([], ["two"], ["2029"], ["2027", "--term", "5"], ["2027", "--page", "2"]):
        invoke(2, bad)
    for page in ("", PAGE[:-11], PAGE.replace("August 2026", "August 2999"), PAGE + '<a rel="next">',
                 PAGE.replace("web-assets", "wrong"), PAGE + PAGE):
        invoke(6, page=page)
    for attr in ("hidden", 'style="display:none"', 'aria-hidden="true"', 'style="visibility:hidden"'):
        page = PAGE.replace("<a ", f"<div {attr}><div><a ").replace("</a>", "</a></div></div>")
        invoke(6, page=page)
    for br in ("<w:br/>", "<w:tab/>", "<w:cr/>", "</w:r></w:p><w:p><w:r>"):
        xml = XML.replace("10 March 2027", f"1</w:t>{br}<w:t>0 March 2027")
        doc = invoke(0, xml=xml)
        assert doc["meta"]["skipped"] == ["row 1, term 1"] and doc["meta"]["returned"] == 3
    invoke(6, failure=(b"not a zip", "", ""))
    for xml in (XML[:-40], XML.replace("Mid-term start date", "End date"), XML.replace("2027", "2026")):
        invoke(6, xml=xml)
    for damaged in ("", "TBC", "31 April 2027", "31 May 2028", "1 April 2027", "<w:strike/>1 June 2027"):
        xml = XML.replace("1 June 2027", damaged)
        data = invoke(0, xml=xml)
        assert [r["term"] for r in data["results"]] == [1, 3, 4]
        assert data["meta"]["partial"] and data["meta"]["skipped"] == ["row 2, term 2"]
        invoke(6, args, xml=xml)
    row = XML.splitlines()[3]
    assert invoke(0, xml=XML.replace(row, ""))["meta"]["skipped"] == ["missing term 2"]
    assert invoke(0, xml=XML.replace(row, row * 2))["meta"]["skipped_count"] == 2
    invoke(4, page=cli.nzfetch.Blocked("challenge"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="25"))
    assert limited["error"]["retry_after"] == "25"
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
