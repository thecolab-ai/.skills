#!/usr/bin/env python3
"""Offline CLI and parser checks for NSW State forest notices."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import INDEX, DETAIL, check_fixture


def invoke(*args, page=INDEX, detail=DETAIL, failure=None, expected=0, final=None):
    def fetch(url, **kw):
        if failure:
            raise failure
        assert url in {cli.URL, cli.BASE + "ClosureDetailsFrame?id=11"}
        return (page if url == cli.URL else detail).encode(), "text/html", final(url) if final else url

    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch), redirect_stdout(io.StringIO()) as out:
        code = cli.main([*args, "--json"])
    payload = json.loads(out.getvalue())
    assert code == expected, payload
    meta = payload["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.URL and meta["publisher"]
    if expected:
        assert payload["error"]["code"] == expected and not payload["results"]
    return payload


def main():
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    check_fixture()
    blank = INDEX.split("<ol>")[0] + "<ol></ol>" + INDEX.split("</ol>")[1].replace("closureLayers.push(null);", "")
    invoke("--match", "EXAMPLE", page=blank, expected=6)
    for bad in ("<!--" + blank + "-->", blank.replace("<ol>", "Unable to load<ol>"),
                blank.replace("</ol>", "</ol>Unavailable"), blank.replace("<h2>", "<h4>")):
        invoke(page=bad, expected=6)
    invoke(page=blank + "<a rel='next'></a>", expected=6)
    invoke("--detail", "11", final=lambda url: url.replace("?id=11", "/?id=11"))
    invoke("--detail", "11", final=lambda url: url.split("?")[0], expected=6)
    listing = invoke("--match", "EXAMPLE")
    assert listing["meta"]["matched"] == 1 and listing["meta"]["total_listed"] == 2
    assert listing["results"][0]["title"] == "Sample & Example Forest"
    assert listing["meta"]["paging_complete"]
    assert invoke("--detail", "11")["meta"]["detail_retrieved_at"].endswith("Z")
    documents = DETAIL.replace("<h3>Location</h3>", (
        '<h3>Documents</h3><ul><li><a href="/example.pdf">Map.pdf</a></li></ul>'
        '<h3>Location</h3>'))
    attached = invoke("--detail", "11", detail=documents)
    assert attached["results"][0]["documents"] == ["Map.pdf"]
    hidden = documents.replace("<ul><li><a", '<ul><!--<a>Old.pdf</a>-->'
                               '<template><a>Placeholder</a></template><li><a')
    assert invoke("--detail", "11", detail=hidden)["results"][0]["documents"] == ["Map.pdf"]
    assert "/example.pdf" not in json.dumps(attached)
    assert invoke("--detail", "11")["results"][0]["documents"] == []
    assert attached["results"][0]["information"] == ["Example track.", "North & east", "South"]
    with patch.object(cli, "fetch", side_effect=[INDEX, documents]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--detail", "11"]) == 0
    assert "Document listed: Map.pdf" in out.getvalue()
    invoke("--detail", "11", detail=documents.replace("<h3>Location</h3>", ""), expected=6)
    assert cli.parse_index(INDEX, date(2025, 11, 30))["12"]["date_context"] == "future start date"
    assert cli.parse_index(INDEX, date(2025, 12, 31))["12"]["date_context"] == "end date passed"
    for args in (["--match", " "], ["--match", " ’ "], ["--match", "xyz"], ["--detail", "11#"], ["--detail", "44"],
                 ["--detail", "11", "--match", "forest"]):
        invoke(*args, expected=2)
    for old, new in [("closureItem1", "closureItem3"), ("id=12", "id=11"),
                     ("</ol>", '<a rel="next">More</a></ol>'), ("closureLayers.push(", "x(")]:
        assert old in INDEX
        invoke(page=INDEX.replace(old, new, 1), expected=6)
    invoke(page=INDEX.replace("<h3>", "<h4>"), expected=6)
    malformed = INDEX.replace("id=12", "id=invalid")
    data = invoke(page=malformed)
    assert data["meta"]["skipped_count"] == 1 and data["results"][0]["id"] == "11"
    assert data["meta"]["skipped"][0]["title"] == "Other Forest"
    assert data["meta"]["skipped"][0]["id"] is None
    invoke("--match", "Other", page=malformed, expected=6)
    with patch.object(cli, "fetch", return_value=malformed), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "Skipped 1 unverified notices" in out.getvalue() and "Other Forest" in out.getvalue()
    for old, new, skipped_id in [("<h3>", "<h4>", "11"),
                                 ("2025-07-01T14", "9999-12-31T23", "11"),
                                 ("<h3>Other", "<h3>Different", "12"),
                                 ("2025-07-01T14:01:00.0000000Z", "", "11"),
                                 ("2025-12-30", "2024-12-30", "12"),
                                 ("further notice", "", "11"), ("0000000Z", "0000000", "11")]:
        broken = INDEX.replace(old, new, 1)
        query = "Other" if skipped_id == "11" else "Sample"
        partial = invoke("--match", query, page=broken)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total_listed"] == 2
        assert meta["skipped"][0]["id"] == skipped_id and meta["skipped"][0]["title"]
        assert meta["matched"] == 1 and partial["results"][0]["id"] != skipped_id
        unavailable = invoke("--detail", skipped_id, page=broken, expected=6)
        assert "unknown" in unavailable["error"]["message"].lower()
        invoke("--match", "missing", page=broken, expected=6)
    invoke(page=INDEX.replace("0000000Z", "0000000"), expected=6)
    invoke(page=INDEX.replace("further notice", "").replace("id=12", "id=11"), expected=6)
    for page in ("", INDEX[:-25], "<html><ol></ol></html>"):
        invoke(page=page, expected=6)
    for bad in (DETAIL.replace("2025", "2026"), DETAIL.replace("Sample", "Other"),
                DETAIL.replace("More Information", "More"), DETAIL[:-12]):
        invoke("--detail", "11", detail=bad, expected=6)
    invoke(failure=cli.nzfetch.Blocked("blocked"), expected=4)
    invoke(failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(failure=cli.nzfetch.RateLimited("429", retry_after="120"), expected=4)
    assert limited["error"]["retry_after"] == "120"
    print(json.dumps(audit))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    raise SystemExit(main())
