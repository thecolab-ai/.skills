#!/usr/bin/env python3
"""Check paired views, header association and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import fixture


def check(page, expected, *args):
    with patch.object(cli, "fetch_text", side_effect=page if isinstance(page, list) else [page]) as fetch:
        with redirect_stdout(io.StringIO()) as output:
            assert cli.main([*args, "--json"]) == expected, output.getvalue()[:300]
        data = json.loads(output.getvalue())
        assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
        if expected:
            assert data["error"]["code"] == expected and not data["results"]
        assert fetch.call_count == (len(page) if isinstance(page, list) else int(page is not None))
        return data


def checks():
    page = fixture()
    header = fixture("detail")
    data = check(page, 0, "search")
    assert data["meta"]["listed"] == data["meta"]["total"] == 2 and data["meta"]["paging_complete"]
    assert check(page, 0, "search", "tamaki")["results"] == data["results"][:1]
    assert check(page, 0, "search", "& road")["results"][0]["slug"] == "new_tank"
    check(None, 2, "search", " ")
    check(None, 2, "project")
    check(page, 2, "search", "unknown")
    check(page, 2, "project", "../pipe-A")
    check(page, 2, "project", "pipe-a")
    for a, b in (("Learn more", "Load more"), ("</main>", '<a rel="next">Next</a></main>')):
        check(page.replace(a, b, 1), 6, "search")

    def with_link(relation):
        head = f"<head><link {relation} href='?page=2'></head>"
        return page.replace("<html>", "<html>" + head)

    for relation in ("rel=next", "rel='alternate next'", 'REL = "NeXt\talternate"', 'rel="next"'):
        check(with_link(relation), 6, "search")
    check(with_link('rel="nextdoor"'), 0, "search")
    for bad in ("", page + page, page[:-10], page.replace("pipe-A", "new_tank")):
        check(bad, 6, "search")
    data = check([page, header], 0, "project", "pipe-A")
    row, = data["results"]
    assert row["url"] == data["meta"]["source_url"] == cli.ROOT + "/pipe-A"
    assert row["duration"] == "2018 – early 2020" and row["location"] == "Example road"
    assert row["project_status"] == "Construction" and row["headings"] == ["Overview", "Pipe now open"]
    assert data["meta"]["latest_data"] is None and "stale" in data["meta"]["warning"]
    blank = header.replace("Construction", "")
    result = check([page, blank], 0, "project", "pipe-A")
    assert result["results"] == [dict(row, project_status=None)]
    with patch.object(cli, "fetch_text", side_effect=[page, blank]), redirect_stdout(io.StringIO()) as output:
        assert cli.main(["project", "pipe-A"]) == 0
        assert "header status unknown" in output.getvalue()
    for bad in ("", header[:-10], header.replace("Duration", "Years"), header.replace("Sample", "Other"),
                header.replace("Status", "Stage"), header.replace("Location", "Status"),
                header.replace("2018 – early 2020", ""), header.replace("Example road", "")):
        check([page, bad], 6, "project", "pipe-A")
    check(cli.nzfetch.Blocked("403"), 4, "search")
    check(cli.nzfetch.FetchError("timeout"), 5, "search")
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert check([page, limited], 4, "project", "pipe-A")["error"]["retry_after"] == "120"


def check_partial():
    page = fixture()
    for a, b in (("Tāmaki", ""), ("pipe-A", "pipe-B"), ("Sample pipe", "Example tank"),
                 ("Sample pipe", "�"), ("Upgrade in Tāmaki", "")):
        odd = page.replace(a, b, 1)
        result = check(odd, 0, "search")
        assert [r["slug"] for r in result["results"]] == ["new_tank"]
        meta = result["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["listed"] == 2 and meta["total"] == 1
        assert "card 1" in meta["skipped"][0] and "pipe-A" in meta["warning"]
    # Two cards sharing a slug are ambiguous. A third, unrelated card is still verifiable.
    lines = page.splitlines()
    expanded = "\n".join([*lines[:3], lines[1], *lines[3:5], lines[3], lines[5]])
    result = check(expanded, 0, "search")
    assert result["meta"]["skipped_count"] == 2 and result["results"][0]["slug"] == "new_tank"
    check("<html><!--" + page[6:-7] + "--></html>", 6, "search")
    odd = page.replace("Sample pipe", "")
    for args in (("search", "pipe"), ("project", "pipe-A")):
        error = check(odd, 6, *args)
        assert error["meta"]["skipped_count"] == 1 and "pipe-A" in error["error"]["message"]
    assert check(odd, 0, "search", "tank")["meta"]["partial"]
    assert check([page.replace("Example tank", ""), fixture("detail")], 0,
                 "project", "pipe-A")["meta"]["partial"]
    check(page.replace("Sample pipe", "").replace("Example tank", ""), 6, "search")
    check(page.replace('class="card ', 'class="other ', 1), 6, "search")
    # A summary outside the mobile link cannot corroborate the desktop card.
    detached = page.replace('<p class="typography-paragraph-b4">Upgrade in Tāmaki</p></a>',
                            '</a><p class="typography-paragraph-b4">Upgrade in Tāmaki</p>')
    assert check(detached, 0, "search")["meta"]["skipped_count"] == 1
    check(detached, 6, "search", "tamaki")


def check_documents():
    url = "https://assets.watercare.co.nz/media/Example_01.pdf"
    link = f'<a href="{url}"><strong>May &amp; June</strong> update</a>'
    others = link.replace("assets.watercare.co.nz", "other.invalid") + link.replace(".pdf", ".pdf?x=y")
    second = url.replace("01", "02")
    links = ('<details><summary><span>Example road</span></summary>' + link + link + others
             + '</details>' + link.replace(url, second))
    header = fixture("detail").replace("</main>", links + "</main>")
    doc = check([fixture(), header], 0, "project", "pipe-A")["results"][0]
    assert doc["document_count"] == 2 and "documents" not in doc
    doc = check([fixture(), header], 0, "project", "pipe-A", "--documents")["results"][0]
    assert doc["documents"] == [
        {"label": "May & June update", "url": url, "section": "Example road"},
        {"label": "May & June update", "url": second, "section": None}]
    nested = header.replace("</summary>", "").replace("</details>", "</summary></details>")
    assert check([fixture(), nested], 0, "project", "pipe-A", "--documents")["results"][0] == doc
    unwrapped = nested.replace("<span>", "").replace("</span>", "")
    assert check([fixture(), unwrapped], 0, "project", "pipe-A", "--documents")["results"][0] == doc
    grouped = ('<details><summary>Outer</summary><details><summary>Inner</summary>' + link
               + '</details>' + link.replace(url, second) + '</details>')
    page = fixture("detail").replace("</main>", grouped + "</main>")
    docs = check([fixture(), page], 0, "project", "pipe-A", "--documents")["results"][0]["documents"]
    assert [d["section"] for d in docs] == ["Inner", "Outer"]
    check(None, 2, "search", "--documents")
    with patch.object(cli, "fetch_text", side_effect=[fixture(), header]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["project", "pipe-A", "--documents"]) == 0
        assert url in out.getvalue() and "Example road | May & June update" in out.getvalue()
    with patch.object(cli, "fetch_text", side_effect=[fixture(), header]), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["project", "pipe-A"]) == 0
        assert url not in out.getvalue() and "2 PDF links" in out.getvalue()


def check_empty_listing():
    sample = fixture()
    empty = sample.split("</h2>")[0] + "</h2></main></html>"
    for page in (empty, sample.replace('class="card ', 'class="changed '),
                 empty.replace("</main>", "unavailable</main>")):
        check(page, 6, "search", "pipe")


def check_interstitial():
    for message in ("<h1>Service unavailable</h1>", "<h1><span>Service</span> unavailable</h1>",
                    "<h1>Service unavailable", '<meta http-equiv="refresh" content="0">'):
        page = fixture().replace("<html>", "<html>" + message)
        check(page, 6, "search")


def check_redirects():
    url = cli.ROOT
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"page", "text/html", url + "/")
        assert cli.fetch_text(url) == "page"
        fetch.return_value = (b"page", "text/html", cli.ROOT + "/project")
        try:
            cli.fetch_text(url)
        except ValueError as exc:
            assert "redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_interstitial()
    check_redirects()
    check_empty_listing()
    check_partial()
    check_documents()
    import cli
    assert cli.folded("Hawke’s Bāy–2026") == cli.folded("Hawkes Bay 2026")
    assert cli.folded(" \u200b’ ") == ""

    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        checks()
        report["checks"].extend(["project cards", "pagination", "status and heading conflict", "unknowns", "blocked"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
