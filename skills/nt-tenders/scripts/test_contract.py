#!/usr/bin/env python3
"""Exercise page boundaries, time conversion, filters and failures."""
from contextlib import redirect_stdout
import io
import json
from unittest.mock import patch

import cli
from contract_test import run_contract_test
from smoke_test import PAGE, SKILL, fixture


def run(*pages, term=None, code=0, redirect=lambda url: url):
    args = ["--json"]
    if term is not None:
        args += ["--find", term]
    replies = iter(pages)

    def fetch(url, **kwargs):
        page = next(replies)
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", redirect(url)

    with patch.object(cli, "SIZE", 1), patch.object(cli.nzfetch, "fetch_bytes", side_effect=fetch) as get:
        with redirect_stdout(io.StringIO()) as out:
            assert cli.main(args) == code
    assert get.call_count == len(pages)
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.SOURCE and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def checks():
    fixture()
    blank = (SKILL / "tests/fixtures/empty.html").read_text()
    empty = run(blank, redirect=lambda url: url.replace("?page=1&size=1", "/?size=1&page=1"))
    run(blank, code=6, redirect=lambda url: url.split("?")[0])
    run(blank, code=6, redirect=lambda url: url.replace("Current", "Closed"))
    run(blank, code=6, redirect=lambda url: url + "&titleOrNumber=other")
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (blank.encode(), "text/html", url)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0 and "No current tenders listed" in out.getvalue()
    for extra in ("Unavailable", "<a rel='next'></a>"):
        run(blank.replace("</div>", extra + "</div>"), code=6)
    assert empty["results"] == [] and "listed" in empty["meta"]["note"]
    first = PAGE.replace('records="1"', 'records="2"')
    second = first.replace("101?", "102?").replace("REF-001", "NEW").replace("02:00 PM", "12:00 AM")
    data = run(first, second, term="nEw")
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == 2 and meta["matched"] == 1
    assert meta["pages"][1]["url"].endswith("page=2&size=1") and meta["latest_data"] is None
    row, = data["results"]
    assert row["deadline_passed_at_retrieval"] and row["closing_at"] == "2023-06-05T00:00:00+09:30"
    for term in (None, "sAMple", "hýdraulic", "pipes &", "ref-001"):
        assert run(PAGE, term=term)["meta"]["matched"] == 1
    for term in ("Rēf–001", "“Quote REF-001”"):
        assert run(PAGE, term=term)["results"][0]["matched_fields"] == ["number"]
    described = PAGE.replace(">Example<", ">Alice&#39;s anti-slip &amp; hidden fittings<")
    item, = run(described, term="Ālice’s anti–slip")["results"]
    assert item["description"] == "Alice's anti-slip & hidden fittings" and item["matched_fields"] == ["description"]
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (described.encode(), "text/html", url)), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--find", "anti-slip"]) == 0 and item["description"] in out.getvalue()
    short = PAGE.replace('<div class="tender-card__description-text collapse">Example</div></div>', '')
    short = short.replace('<div class="tender-card__description">', '')
    assert run(short)["results"][0]["description"] is None
    formatted = PAGE.replace(">Example<", ">Supply<br />and <strong>install</strong><")
    assert run(formatted, term="supply and install")["results"][0]["description"] == "Supply and install"
    # An invalid deadline cannot make a repeated reference or detail link unique.
    damaged = first.replace("ACST", "ACDT")
    run(damaged, second.replace("NEW", "REF-001"), code=6)
    run(damaged, second.replace("102?", "101?"), code=6)
    withdrawn = PAGE.replace('class="tender-card__description"', 'class="tender-card__description" style="text-decoration:line-through"')
    run(withdrawn, code=6)
    run(PAGE.rstrip().removesuffix("</div>") + "Service unavailable</div>", code=6)
    for damaged in (first.replace("ACST", "ACDT"), first.replace("/Tender/Details/", "/removed/"),
                    first.replace("Example", "<del>Removed</del>"), first.replace("Example", "\ufffd")):
        partial = run(damaged, second, term="NEW")
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert "REF-001" in partial["meta"]["skipped"][0] and partial["meta"]["pages"][0]["count"] == 1
        assert [r["number"] for r in partial["results"]] == ["NEW"]
        assert run(damaged, second, term="REF-001", code=6)["meta"]["skipped_count"] == 1
    run(PAGE.replace("<div><div", "Unavailable<div><div"), code=6)
    run(term="  ", code=2)
    run(PAGE, term="absent", code=2)
    run(first, first, code=6)
    run(first, second, code=6, redirect=lambda url: url.replace("page=2", "page=1"))
    run(first, second.replace("102?", "101?"), code=6)
    run(first, second.replace('records="2"', 'records="3"'), code=6)
    for bad in ("", PAGE[:-8], PAGE.replace("ACST", "ACDT"), PAGE.replace("05/06", "31/02"),
                PAGE.replace("agency-text", "address"), PAGE.replace("Quote", "Award"),
                PAGE.replace("Hydraulic", ""), PAGE.replace(">Current<", ">Closed<"),
                PAGE.replace('records="1"', 'records="0"'), PAGE.replace('records="1"', 'records="12"')):
        run(bad, code=6)
    run(cli.nzfetch.Blocked("403"), code=4)
    run(first, cli.nzfetch.FetchError("timeout"), code=5)
    limited = run(first, cli.nzfetch.RateLimited("429", retry_after="20"), code=4)
    assert limited["error"]["retry_after"] == "20" and not limited["meta"]["paging_complete"]


if __name__ == "__main__":
    checks()
    raise SystemExit(run_contract_test(SKILL))
