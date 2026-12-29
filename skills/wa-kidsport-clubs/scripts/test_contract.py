#!/usr/bin/env python3
"""Offline checks for KidSport pagination, bad records and errors."""
import json

from unittest.mock import patch

import cli
from smoke_test import ROOT, PAGE, fixtures, invoke
from contract_test import audit_skill


def response(rows, total, page=1, more=False):
    return dict(PAGE, page=page, clubs=dict(totalcount=total, morerecords=more, data=rows))


def main():
    report = audit_skill(ROOT)
    assert report["ok"], report
    fixtures()
    invoke(term="A & B", page=dict(PAGE, keyword="A &amp;amp; B"))
    for term in ("", "  ", "*", "Foo%Bar", "foo_bar", "[abc]"):
        invoke(term=term, code=2)
    invoke("--page", "0", code=2)
    invoke("--sport", "Cricket", code=2)
    data = invoke(page=response([], 0))
    assert data["results"] == []
    from contract_test import assert_empty_text
    with patch.object(cli, "lookup", return_value=data):
        assert_empty_text(cli.main, [], "Current participation unknown")
    invoke("--page", "3", page=response([], 52, page=3), code=2)
    a, b = rows = PAGE["clubs"]["data"]
    first = response([dict(a, Id=str(i)) for i in range(50)], 52, more=True)
    m = invoke(page=first)["meta"]
    assert m["next_page"] == 2 and not m["paging_complete"] and m["returned"] == 50
    m = invoke("--page", "2", page=response(rows, 52, page=2))["meta"]
    assert m["paging_complete"] and m["total"] == 52 and m["next_page"] is None
    for page in (None, {}, dict(response([], 0), error="unavailable"), dict(PAGE, keyword="Different"), dict(PAGE, page=2), response([], 5),
                 response(rows, 2, more=True), response(rows, 5000), response([a, a], 2)):
        invoke(page=page, code=6)
    for bad in (None, {}, dict(a, KidSport="Pending"), dict(a, Status="Inactive"),
                dict(a, PreferredName=" "), {k: v for k, v in a.items() if k != "Sports1"}):
        data = invoke(page=response([bad, b], 2))
        assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
        assert data["results"][0]["name"] == "Example Racquets"
    invoke(page=cli.nzfetch.Blocked("403"), code=4)
    invoke(page=cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke(page=cli.nzfetch.RateLimited("429", retry_after="15"), code=4)
    assert limited["error"]["retry_after"] == "15"
    print(json.dumps(report))


if __name__ == "__main__":
    main()
