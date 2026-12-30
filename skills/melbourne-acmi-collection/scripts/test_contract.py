#!/usr/bin/env python3
"""Offline catalogue checks with trimmed ACMI records."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())


def response(data, final=None):
    def fetch(url, **kwargs):
        if isinstance(data, Exception):
            raise data
        return json.dumps(data).encode(), "application/json", final or url
    return fetch


def run(code, data, *args, final=None):
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response(data, final)), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    doc = json.loads(out.getvalue())
    assert code == actual, doc
    assert doc["meta"]["source_url"].startswith(cli.API) and doc["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert not doc["results"] and doc["error"]["code"] == code
    return doc


def fixtures():
    a, b, c = SAMPLE
    result = run(0, a, "--id", "108732")
    assert result["results"][0]["url"].endswith("/108732--acmipark/")
    assert not result["meta"]["partial"]
    run(6, a, "--id", "90006")
    run(6, dict(a, unpublished=True), "--id", "108732")
    run(2, None, "--id", "B1004596")
    run(2, None, "--id", "108732", "--page", "1")
    run(2, None, "--title", " ", "--page", "2")
    run(2, None, "--title", "x", "--page", "0")

    def link(n):
        return f"http://api.acmi.net.au/search/?query=demo&field=title&resource=works&size=10&page={n}"

    args = ["--title", "demo"]
    page = dict(count=3, results=SAMPLE, previous=None, next=link(2))
    accented = dict(page, count=1, results=[dict(a, id=60827, title="Pokémon Go (2016)")],
                    next=link(2).replace("demo", "Pok%C3%A9mon"))
    assert run(0, accented, "--title", "Pokémon")["results"][0]["id"] == 60827
    damaged = dict(a, creators_primary=[dict(name="Studio"), None], creators_other=[dict(name="  ")])
    incomplete = run(0, damaged, "--id", "108732")
    assert incomplete["meta"]["partial"] and incomplete["results"][0]["credits_incomplete"]
    assert incomplete["results"][0]["credits"] == [dict(name="Studio", role=None, primary=True)]
    for query, accented_query, encoded in [("Māori", "M%C4%81ori", "Maori"),
                                           ("Ame\u0301lie", "Am%C3%A9lie", "Amelie")]:
        empty_page = dict(page, count=0, results=[], next=link(2).replace("demo", accented_query),
                          max_score=None, took=1)
        ranked = dict(page, next=link(2).replace("demo", encoded))

        def replies(url, **kwargs):
            if accented_query in url:
                return response(empty_page)(url)
            if url.endswith("page=2"):
                return response(dict(ranked, count=13, previous=link(1).replace("demo", encoded),
                                     next=link(3).replace("demo", encoded)))(url)
            return response(ranked)(url)

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as calls:
            found = cli.lookup(["--title", query])
            assert calls.call_count == 2 and found["results"]
            assert "query=" + encoded + "&" in found["meta"]["source_url"]
            last = cli.lookup(["--title", query, "--page", "2"])
            assert calls.call_count == 4 and last["meta"]["page"] == 2 and last["meta"]["returned"] == 3
        run(0, ranked, "--title", query, "--folded")
        run(6, ranked, "--title", query)  # mismatched first response is not a verified zero
        run(5, cli.nzfetch.FetchError("timeout"), "--title", query)
    run(0, dict(page, next=link(2).replace("demo", "O%E2%80%99Brien")), "--title", "O’Brien", "--literal")
    run(2, None, "--id", "108732", "--folded")
    for query, encoded in [("‘Muriel’s Wedding’", "Muriel%27s+Wedding"),
                           ("Rabbit–Proof Fence", "Rabbit-Proof+Fence"),
                           ("ガメラ", "%E3%82%AC%E3%83%A1%E3%83%A9")]:
        ranked = dict(page, next=link(2).replace("demo", encoded))
        found = run(0, ranked, "--title", query)
        assert "query=" + encoded + "&" in found["meta"]["source_url"]
    work = dict(a, creators_primary=[dict(name="Studio", role="creator")],
                creators_other=[dict(name="Artist", role="animator")])
    assert run(0, work, "--id", "108732")["results"][0]["credits"] == [
        dict(name="Studio", role="creator", primary=True), dict(name="Artist", role="animator", primary=False)]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response(work)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--id", "108732"]) == 0
    assert "Other | animator | Artist" in out.getvalue()
    bad = dict(b, slug="")
    skipped, = run(0, dict(page, results=[a, bad, c]), *args)["meta"]["skipped"]
    assert (skipped["title"], skipped["id"]) == ("Rabbit Control", 114946)
    private, = run(0, dict(page, results=[a, dict(b, unpublished=True), c]), *args)["meta"]["skipped"]
    assert "title" not in private and "id" not in private
    doc = run(0, page, *args)
    assert doc["meta"]["paging_complete"] and doc["meta"]["next_page"] is None
    assert doc["results"][1]["record_type"] == "group" and doc["results"][1]["creator_credit"] is None
    assert doc["results"][2]["production_dates"][0]["notes"] == "Estimated date"
    final = dict(page, count=13, previous=link(1), next=link(3))
    last = run(0, final, *args, "--page", "2")["meta"]
    assert last["partial"] and last["next_page"] is None and not last["paging_complete"]
    run(6, dict(final, error="maintenance"), *args, "--page", "2")
    outside = dict(final, results=[], count=3)
    run(2, outside, *args, "--page", "2")
    run(6, dict(outside, error="unavailable"), *args, "--page", "2")
    run(6, final, *args)
    run(6, dict(page, next=link(2).replace("demo", "other")), *args)
    run(6, dict(page, results=[]), *args)
    run(6, dict(page, count=0, results=[]), *args)
    assert run(0, dict(page, count=32), *args)["meta"]["missing_count"] == 7
    assert run(0, dict(page, results=[a, a, c]), *args)["meta"]["skipped_count"] == 2
    for bad in [None, dict(b, unpublished=True), dict(b, slug=""), dict(b, production_dates=[None]),
                dict(b, record_type="creator"), dict(b, title=" ")]:
        result = run(0, dict(page, results=[a, bad, c]), *args)
        assert [x["id"] for x in result["results"]] == [108732, 90006]
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["position"] == 2
    run(4, cli.nzfetch.Blocked("403"), *args)
    run(5, cli.nzfetch.FetchError("timeout"), *args)
    assert run(4, cli.nzfetch.RateLimited("429", retry_after="60"), *args)["error"]["retry_after"] == "60"


def check_empty():
    empty = json.loads((ROOT / "tests/fixtures/empty.json").read_text())
    title = "zzqxzzxqvwr"
    args = ["--title", title]
    final = cli.API + "search?page=1&resource=works&size=10&field=title&query=" + title
    run(0, empty, *args, final=final)
    for wrong in (cli.API, final.split("&query")[0], final + "&query=x", final.replace("page=1", "page=2")):
        run(6, empty, *args, final=wrong)
    for bad in (dict(empty, next=None), dict(empty, error="maintenance"), dict(empty, max_score=1),
                dict(empty, count=1), dict(empty, results=SAMPLE), {}):
        run(6, bad, *args)
    run(6, empty, "--title", "different")
    run(6, empty, *args, "--page", "2")
    for flags in (["--json"], []):
        args = ["--title", title] + flags
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=response(empty)), redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_empty()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    if not report["ok"]:
        raise SystemExit(1)
    fixtures()
    print("[PASS] work ID, catalogue dates, groups, paging, missing records and failures")
