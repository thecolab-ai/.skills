#!/usr/bin/env python3
"""Check listing completeness, omissions and error reporting offline."""
import json
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from smoke_test import DATA, PAGE, ROOT, cli, fixture, fixtures, invoke
from contract_test import audit_skill


def check_empty_listing():
    raw = (ROOT / "tests/fixtures/empty.json").read_bytes()
    empty = json.loads(raw)
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        fixture(expected, data={"status": status, "error": {"reason": "unavailable"}})
    fixture(6, page="<!--" + PAGE + "-->", data=empty)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        page = (PAGE.encode(), "text/html", cli.URL + "/")
        for flags in (["--json"], []):
            fetch.side_effect = [page, (raw, "application/json", cli.API)]
            with redirect_stdout(StringIO()) as out:
                assert cli.main(flags) == 0, out.getvalue()
            assert json.loads(fetch.call_args.kwargs["data"]) == cli.query(PAGE)
            assert "No orders listed" in out.getvalue()
            if flags:
                data = json.loads(out.getvalue())
                assert data["results"] == [] and "error" not in data and data["meta"]["total"] == 0
        for body, url in [(raw, cli.BASE), (raw, cli.API + "?q=*"), (b"", cli.API), (b"{}", cli.API)]:
            fetch.side_effect = [page, (body, "application/json", url)]
            assert invoke()[0] == 6
        fetch.side_effect = [(PAGE.encode(), "text/html", cli.BASE)]
        assert invoke()[0] == 6
    for bad in (dict(empty, timed_out=True), dict(empty, error="maintenance"),
                dict(empty, status="maintenance"), dict(empty, _shards=dict(empty["_shards"], successful=0)),
                dict(empty, hits=dict(empty["hits"], max_score=1))):
        fixture(6, data=bad)


if __name__ == "__main__":
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(ROOT)
    fixtures()
    for args in (("--type", "other"), ("--page", "2"), ("--search", " "), ("--search", "absent"),
                 ("--type", "rectification", "--search", "site 2")):
        fixture(2, *args)
    for page in ("", PAGE[:-20], PAGE.replace("agency_name", "changed"), PAGE.replace("Stop", "Other")):
        fixture(6, page=page)
    hits = DATA["hits"]
    first, last = hits["hits"]
    row = first["_source"]
    sample = dict(DATA, hits=dict(hits, hits=[{"_source": dict(row, summary=["78–90 King’s Road"])}, last]))
    found = fixture(0, "--search", "78-90 King's Road", data=sample)
    assert found["results"][0]["summary"] == "78–90 King’s Road"
    located, = fixture(0, "--search", "SP 100536", "--type", "rectification")["results"]
    assert located["notice_text"] == "The original order was replaced. Example & Company, SP100536"
    assert fixture(0, "--search", "was replaced")["results"] == [located]
    fixture(2, "--search", "SP100536", "--type", "stop-work")
    address = dict(row, summary=["Unit 3 & 4, 11 John Street, Lidcombe, NSW (Lot 23 / DP 93231)"])
    sample = dict(DATA, hits=dict(hits, hits=[{"_source": address}, last]))
    for term in ("11 John Street Lidcombe", "DP93231", "Lot 23 DP93231", "Unit 3 and 4"):
        assert fixture(0, "--search", term, data=sample)["meta"]["returned"] == 1
    # Literal title and summary fragments still match at punctuation boundaries.
    for term in ("Unit 3 &", "& 4", "/ DP 93231", "& Company"):
        assert fixture(0, "--search", term, data=sample)["results"][0]["id"] == 1
    modified = dict(row, html_content=["<p>Date of 1<sup>st</sup> modification</p>"
                                      "<p>See <a href='/order'>order</a>.</p>"])
    sample = dict(DATA, hits=dict(hits, hits=[{"_source": modified}, last]))
    match, = fixture(0, "--search", "1st modification", data=sample)["results"]
    assert match["notice_text"] == "Date of 1st modification See order."
    with patch.object(cli, "fetch_register", return_value=PAGE), patch.object(cli, "fetch_orders", return_value=DATA), \
            redirect_stdout(StringIO()) as out:
        assert cli.main(["--search", "SP 100536"]) == 0
    assert "The original order was replaced." in out.getvalue()
    for content in ([], [None], ["<script>Example</script>"], ["<p>&nbsp;</p>"]):
        broken = dict(row, html_content=content)
        sample = dict(DATA, hits=dict(hits, hits=[{"_source": broken}, last]))
        partial = fixture(0, data=sample)
        assert partial["meta"]["partial"] and partial["results"][0]["unknown_fields"] == ["notice_text"]
        missing = fixture(6, "--search", "SP100536", data=sample)["meta"]
        assert missing["skipped_count"] == 1 and "Order 1" in missing["skipped"][0]
        assert fixture(0, "--search", "site 2", data=sample)["meta"]["returned"] == 1
    for bad in (None, {}, dict(DATA, timed_out=True), dict(DATA, _shards=dict(DATA["_shards"], failed=1)),
                dict(DATA, terminated_early=True), dict(DATA, hits=dict(hits, hits=[first])),
                dict(DATA, hits=dict(hits, total={"value": 2, "relation": "gte"})),
                dict(DATA, hits=dict(hits, hits=[first, first])),
                dict(DATA, hits=dict(hits, total={"value": 1, "relation": "eq"}, hits=[]))):
        fixture(6, data=bad)
    for bad in (None, {}, dict(row, status=[False]), dict(row, title=["&nbsp;"]), dict(row, nid=[]),
                dict(row, name_category=list(cli.KINDS.values())), dict(row, url=["//example.com"])):
        data = dict(DATA, hits=dict(hits, hits=[{"_source": bad}, last]))
        meta = fixture(0, data=data)["meta"]
        assert meta["partial"] and meta["returned"] == meta["skipped_count"] == 1
        fixture(6, "--type", "rectification", data=data)
    for stamp in ("", 1, None, 4102488000):
        bad = dict(row, summary=[], resource_date=[stamp])
        data = dict(DATA, hits=dict(hits, hits=[{"_source": bad}, last]))
        item = fixture(0, data=data)["results"][0]
        assert item["published"] is item["summary"] is None and len(item["unknown_fields"]) == 2
        fixture(6, "--search", "site 1", data=data)
        assert fixture(0, "--search", "site 2", data=data)["meta"]["skipped_count"] == 1
    unavailable = cli.nzfetch.FetchError("503")
    unavailable.retry_after = "20"
    for failure, expected in ((unavailable, 5),
                              (cli.nzfetch.Blocked("403"), 4),
                              (cli.nzfetch.UnexpectedReply("invalid JSON"), 6),
                              (cli.nzfetch.RateLimited("429", retry_after="45"), 4)):
        with patch.object(cli, "fetch_register", return_value=PAGE), \
                patch.object(cli, "fetch_orders", side_effect=failure):
            code, data = invoke()
            assert code == expected and data["error"].get("retry_after") == failure.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
