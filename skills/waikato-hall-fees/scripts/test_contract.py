#!/usr/bin/env python3
"""Offline tests for rate columns, conflicting totals and access errors."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixture
from contract_test import audit_skill


def invoke(code, *args, page=PAGE, hall="orchard-park"):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out):
        assert cli.main([hall, *args, "--json"]) == code, out.getvalue()
    doc = json.loads(out.getvalue())
    assert doc["meta"]["source_url"].startswith(cli.BASE) and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert doc["error"]["code"] == code and not doc["results"]
    return doc


def checks():
    fixture()
    full = invoke(0)
    assert not full["meta"]["partial"] and full["meta"]["total"] == 3
    assert invoke(0, "--weeks", "37")["results"] == full["results"][1:2]
    invoke(2, hall="tauranga")
    invoke(2, "--weeks", "19")
    invoke(2, "--page", "2")
    for old, new in (("2027", "2026"), ("2026", "2999"), ("Orchard Park", "Elsewhere"),
                     ("Weekly Cost", "Daily Cost"), ("1 Trimester", "2 Trimesters"),
                     ("</html>", ""), ("<section>", "<section hidden>"), ("<table>", '<a rel="next"><table>')):
        invoke(6, page=PAGE.replace(old, new))
    for attr in ('hidden', 'style="display:none"', 'aria-hidden="true"'):
        for i in (PAGE.index("<section>"), PAGE.rindex("<section>")):
            altered = PAGE[:i] + f'<div {attr}><div>' + PAGE[i:].replace("</section>", "</section></div></div>", 1)
            invoke(6, page=altered)
    unrelated = PAGE.replace("<section>", "<div hidden><div></div></div><section>", 1)
    assert invoke(0, page=unrelated)["results"] == full["results"]
    invoke(6, page="")
    for link in ("<a rel=next>Next</a>", '<a href="?p=2">Next</a>', '<link rel = "alternate NEXT">', "<a REL='Next'>more</a>"):
        invoke(6, page=PAGE.replace("</html>", link + "</html>"))
    for damaged in ("", "TBC", "<s>$200</s>", "&#xfffd;200", "<span style='visibility:collapse'>$200</span>"):
        page = PAGE.replace("$200", damaged)
        result = invoke(0, page=page)
        assert result["meta"]["partial"] and result["meta"]["skipped_count"] == 1
        assert result["results"] == full["results"][-1:]
        invoke(6, "--weeks", "18", page=page)
    staff = invoke(0, page=PAGE.replace("$130", "<span hidden>$130</span>"))
    assert staff["meta"]["partial"] and len(staff["meta"]["additional_charges"]) == 1
    result = invoke(0, page=PAGE.replace("$7,400", "$7,000"))
    assert result["meta"]["partial"] and result["meta"]["conflicting_contracts"] == ["Sample rooms 37 weeks"]
    assert result["results"][1]["total_nzd"] == 7000 and result["results"][1]["warning"]
    assert not result["results"][0]["warning"]
    invoke(4, page=cli.nzfetch.Blocked("403"))
    assert invoke(4, page=cli.nzfetch.RateLimited("429", retry_after="20"))["error"]["retry_after"] == "20"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))


if __name__ == "__main__":
    report = audit_skill(ROOT)
    checks()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
