#!/usr/bin/env python3
"""Offline GrantsNT checks."""
from copy import deepcopy
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import PAGES, ROOT, fixtures, invoke, response
from contract_test import audit_skill


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    assert [r["id"] for r in invoke("--search", "OFFICE")["results"]] == [10, 12]
    assert invoke("--search", "another")["meta"]["returned"] == 1
    for args in (["--search", " "], ["--search", "unlisted"], ["--page", "2"]):
        invoke(*args, code=2)
    first, last = PAGES
    # A bad date cannot hide a repeated result from another page.
    for key in ("publicContentId", "slug"):
        pages = deepcopy(PAGES)
        pages[1]["results"][0][key] = first["results"][0][key]
        pages[1]["results"][0]["applicationsClose"] = "missing"
        invoke(pages=pages, code=6)
        # A corrupt link cannot hide a valid repeated ID, or vice versa.
        if key == "publicContentId":
            pages[1]["results"][0]["slug"] = "../broken"
        else:
            pages[1]["results"][0]["publicContentId"] = None
        invoke(pages=pages, code=6)
    for pages in ([{}], [None], [dict(totalRecords=-1, results=[])], [first, first], [first, dict(last, totalRecords=4)],
                  [first, dict(last, results=[])], [first, dict(last, results=first["results"][:1])]):
        invoke(pages=pages, code=6)
    for field, value in [("agency", ""), ("title", []), ("slug", "../path"), ("applicationsOpen", "2024-02-01"),
                         ("applicationsClose", "2027-06-15T10:00:00"), ("applicationsClose", "2020-01-01T10:00:00Z")]:
        pages = deepcopy(PAGES)
        pages[0]["results"][0][field] = value
        m = invoke(pages=pages)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"][0]["position"] == 1
        assert m["returned"] == 2
        invoke("--search", "sample 1", pages=pages, code=6)
    invoke(pages=[cli.nzfetch.Blocked("403")], code=4)
    invoke(pages=[first, cli.nzfetch.FetchError("timeout")], code=5)
    limited = invoke(pages=[cli.nzfetch.RateLimited("429", retry_after="9")], code=4)
    assert limited["error"]["retry_after"] == "9"
    print(json.dumps(report))


def check_notice_details():
    pages = deepcopy(PAGES)
    sample, malformed = pages[0]["results"]
    sample.update(publicContentTypeDescription="Third Party Supplier Content",
                  isIndividualEligible=False, isOrganisationEligible=True,
                  categories=[" Sample category ", "Education and Learning "])
    malformed.update(publicContentTypeDescription=[], isIndividualEligible="false",
                     isOrganisationEligible=1, categories=["Example", None])
    first, second, third = invoke(pages=pages)["results"]
    assert first["notice_type"] == "Third Party Supplier Content"
    assert first["categories"] == ["Sample category", "Education and Learning"]
    assert first["individual_flag"] is False and first["organisation_flag"] is True
    for key in ("notice_type", "individual_flag", "organisation_flag", "categories"):
        assert second[key] is None and third[key] is None
    assert len(second["warnings"]) == 5 and not third["warnings"]
    with patch.object(cli, "PAGE_SIZE", 2), redirect_stdout(StringIO()) as out, \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response(p) for p in pages]):
        assert cli.main([]) == 0
    assert "Supplier Content | Categories Sample category, Education and Learning" in out.getvalue()
    assert "individual no | organisation yes" in out.getvalue()
    assert "individual unknown | organisation unknown" in out.getvalue()
    sample.update(categories=["\ud800"])
    damaged = invoke(pages=pages)
    json.dumps(damaged, ensure_ascii=False).encode("utf-8")
    assert damaged["results"][0]["categories"] is None
    assert "Unrecognised categories" in damaged["results"][0]["warnings"]


def check_empty_listing():
    empty = json.loads((ROOT / "empty.json").read_text())
    for flags in (["--json"], []):
        with (patch.object(cli.nzfetch, "fetch_bytes", return_value=response(empty, cli.SEARCH + "/")),
              redirect_stdout(StringIO()) as out):
            assert cli.main(flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and "error" not in data
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
            assert "listed" in str(data["meta"]).lower()
        else:
            assert "listed" in out.getvalue().lower()
    for bad in (dict(empty, totalRecords=1), dict(empty, next="page2"), dict(empty, errors=["outage"])):
        invoke(pages=[bad], code=6)
    for final in (cli.URL, cli.SEARCH + "?page=2"):
        invoke(pages=[empty], code=6, final=final)


if __name__ == "__main__":
    check_notice_details()
    check_empty_listing()
    assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawkes Bay 2026-27") == "hawkes bay 2026 27"
    assert not cli.plain(" ’ ")
    main()
