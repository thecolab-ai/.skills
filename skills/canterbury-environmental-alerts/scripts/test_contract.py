#!/usr/bin/env python3
"""Check published notices, explicit empty sections and failure handling offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/list.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, topic="lake", code=0, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli, "fetch_text", return_value=page, side_effect=failure):
        assert cli.main([topic, *args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    else:
        assert data["meta"]["source_url"] == cli.URLS[topic]
    return data


def checks():
    for pager in ("<a rel = 'next' href='?page=2'>Next</a>", "<nav class='pagination'>2</nav>",
                  '<a href="?start=10">Next</a>'):
        run(page=PAGE.replace("</html>", pager + "</html>"), code=6)
    blank = PAGE.split(cli.ROW)[0] + "</div></div></section>" + PAGE.split("</section>")[1]
    run(page=blank, code=6)
    mixed = PAGE[:PAGE.index(cli.ELEMENT, PAGE.index(cli.ELEMENT) + 1)] + PAGE[PAGE.rindex(cli.ELEMENT):]
    run(page=mixed, code=6)
    data = run("--find", "kaikoura")
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["matched"] == 1
    assert "safety unknown" in meta["note"] and meta["latest_data"] == "2001-01-02"
    empty, permanent = data["results"]
    assert not empty["entries"] and "no temporary" in empty["notice"]
    record, = permanent["entries"]
    assert record["subtitle"] == "Thursday 1 January - 5pm"
    assert record["text"] == "Example & text. Quoted notice. More"
    assert record["links"] == ["https://www.ecan.govt.nz/info"]
    for missing in ("", '<div class="listpage-item__subtitle"> </div>'):
        partial = run("--find", "quoted", page=PAGE.replace(
            '<div class="listpage-item__subtitle">Thursday 1 January - 5pm</div>', missing))
        assert partial["results"][1]["entries"] == [dict(record, subtitle=None)]
        assert partial["meta"]["partial"] and record["title"] in partial["meta"]["warning"]
    single = PAGE[:PAGE.index(cli.ELEMENT)] + PAGE[PAGE.rindex(cli.ELEMENT):]
    river = single.replace("Lake health", "River health").replace(cli.PERM, cli.TEMP)
    assert run("--find", "quoted", topic="river", page=river)["results"][0]["heading"] == cli.TEMP
    incident = single.replace("Lake health warnings", cli.HEADINGS["incidents"]).replace(
        '<h2 class="element__title">Permanent health warnings</h2>', "")
    assert run(topic="incidents", page=incident)["results"][0]["entries"] == [record]
    for args in (["--find", "missing"], ["--find", " "], ["--page", "2"]):
        run(*args, code=2)
    run(topic="marine", code=2)
    for page in ("", PAGE[:-10], PAGE.replace("Permanent", "Changed"), PAGE.replace("There are", "No"),
                 PAGE.replace("listpage-item__text", "body"), PAGE.replace("href=", "broken="),
                 PAGE.replace("</div>", "", 1), PAGE.replace("<h3>", ""), PAGE.replace("2001-01", "2001-13"),
                 PAGE + '<a rel="next">', PAGE + PAGE):
        run(page=page, code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited, code=4)["error"]["retry_after"] == "15"


def check_empty_results():
    # River uses the same temporary section as lake, without the permanent section.
    page = (PAGE[:PAGE.rindex(cli.ELEMENT)] + PAGE[PAGE.index("</section>"):]).replace(
        cli.HEADINGS["lake"], cli.HEADINGS["river"])
    run(topic="river", page="<!--" + page + "-->", code=6)
    run(topic="river", page=page.replace("There are no", "Loading"), code=6)
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_text", side_effect=[page]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["river", *flags]) == 0
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
        assert "No bulletins listed" in out.getvalue()


def check_real_queries_and_partial_rows():
    for phrase in ("temporary", "Temporary health warnings"):
        empty = run("--find", phrase)
        assert not empty["results"] and empty["meta"]["total"] == 1
        assert cli.TEMP in empty["meta"]["note"] and "no temporary" in empty["meta"]["note"]
    assert run("--find", "permanent")["meta"]["matched"] == 1
    named = PAGE.replace("Sample lake (Kaikōura)", "Example Lake/St Anne’s Lagoon")
    entry = run("--find", "Example Lake – St Annes Lagoon", page=named)["results"][-1]["entries"][0]
    assert entry["link_labels"] == ["More"] and entry["links"] == ["https://www.ecan.govt.nz/info"]
    run("--find", "/", code=2)
    with patch.object(cli, "fetch_text", return_value=named), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["lake"]) == 0
    assert "More https://www.ecan.govt.nz/info" in out.getvalue()

    start = PAGE.index(cli.ROW)
    row = PAGE[start:PAGE.index("\n</div></div>\n</section>")]
    for old, new in (("href=", "broken="), ("Example", "\ufffd"), ("</a></li>", "</li>"),
                     ("listpage-item__text", "body")):
        bad = row.replace("Sample lake (Kaikōura)", "Damaged lagoon").replace(old, new)
        mixed = PAGE[:start] + bad + PAGE[start:]
        data = run("--find", "kaikoura", page=mixed)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 2 and meta["matched"] == 1
        assert "Damaged lagoon" in meta["warning"] and cli.PERM in meta["warning"]
        assert "Damaged lagoon" in run("--find", "Damaged", page=mixed, code=6)["error"]["message"]
    run(page=PAGE.replace("Sample lake", "\ufffd"), code=6)
    run(page=PAGE.replace("</html>", "\ufffd</html>"), code=6)


def check_substrings():
    named = PAGE.replace("Sample lake", "Sample/Lake")
    assert run("--find", "/", page=named)["meta"]["matched"] == 1
    cross = PAGE.replace("Example", "Previous temporary notice")
    empty, permanent = run("--find", "temporary", page=cross)["results"]
    assert empty["notice"] and permanent["entries"][0]["title"] == "Sample lake (Kaikōura)"


def check_pagination():
    pager = '<a href="/list?sort=name&amp;page=2">2</a>'
    run(page=PAGE.replace("</html>", pager + "</html>"), code=6)
    same = cli.URLS["lake"] + "?sort=name&amp;start=10"
    run(page=PAGE.replace("</html>", f'<a href="{same}">2</a></html>'), code=6)
    download = '<a href="document/download/?id=12&amp;start=1">PDF</a>'
    run(page=PAGE.replace("</html>", download + "</html>"))


def check_links():
    for href in ("   ", "https://", "https://example.org/bad path"):
        run(page=PAGE.replace("/info", href), code=6)


def check_redirects():
    url = cli.URLS["lake"]
    args = ["lake"]
    body = PAGE.encode()
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = body, "text/html", url + "/"
        assert "error" not in cli.lookup(args)
        for final in (url.rsplit("/", 1)[0], url + "?page=2"):
            fetch.return_value = body, "text/html", final
            assert cli.lookup(args)["error"]["code"] == 6


if __name__ == "__main__":
    check_substrings()
    check_pagination()
    check_links()
    check_real_queries_and_partial_rows()
    check_redirects()
    check_empty_results()
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    assert cli.fold("Anne’s") == cli.fold("Anne's") == cli.fold("Annes")
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
