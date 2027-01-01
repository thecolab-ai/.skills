#!/usr/bin/env python3
"""Verify releases, pagination and upstream failures offline."""
from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, check_fixture


def run(args, code, *pages):
    output = StringIO()
    with patch.object(cli, "fetch_text", side_effect=pages or [PAGE]), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"].startswith(cli.ROOT)
    assert result["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    args = ["new"]
    assert run(args + ["--search", "demo"], 0)["meta"]["returned"] == 1
    run(["old"], 2)
    run(args + ["--search", " "], 2)
    run(args + ["--search", "unknown"], 2)
    due = PAGE.replace("New Releases", "Upcoming Releases").replace("released 4/Dec/2026", "due 1/Jan/2027")
    due = due.replace("ETA: 2-5 business days", "Pre-order")
    assert run(["upcoming"], 0, due)["results"][0]["date_type"] == "due"
    assert "have passed" in run(["upcoming"], 0, due.replace("2027", "2026"))["meta"]["note"]
    assert "120 days" in run(args, 0, PAGE.replace("4/Dec/2026", "4/Feb/2026"))["meta"]["note"]
    with patch.object(cli, "SIZE", 1):
        first = PAGE.replace('of <span class="info">1', 'of <span class="info">2')
        second = first.replace("Page 1", "Page 2").replace(">1</span>", ">2</span>")
        run(args, 6, first, second)
        second = second.replace("/101/", "/102/").replace("artistname", "composer")
        second = second.replace("albumtitle", "title").replace("</a>", '<span class="performer">Quartet</span></a>')
        data = run(args + ["--search", "quartet"], 0, first, second)
        assert data["meta"]["pages"] == 2 and data["results"][0]["composer"] == "Example Band"
        run(args, 6, first, first)
        run(args, 6, first, second.replace('of <span class="info">2', 'of <span class="info">3'))
        limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        assert run(args, 4, first, limited)["error"]["retry_after"] == "60"
    for old, new in (("stock", "changed"), ("price", "missing"),
                     ("</html>", ""), ("$45.00", "$0.00"), ("</tr>", ""), ("New Releases", "Jazz")):
        run(args, 6, PAGE.replace(old, new))
    price = '<span class="price">$45.00</span>'
    run(args, 6, PAGE.replace(price, "<del>" + price + "</del>"))
    run(args, 6, PAGE.replace("</html>", "<a rel='next'>Next</a></html>"))
    run(args, 6, "")
    run(args, 5, cli.nzfetch.FetchError("timeout"))
    run(args, 4, cli.nzfetch.Blocked("blocked"))


def check_empty_listing():
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    jazz = (fixtures / "empty-jazz.html").read_text()
    # Same upcoming template, with the category substituted throughout.
    empty = jazz.replace("Jazz", "New Zealand")
    args = ["upcoming"]
    wrong = cli.ROOT + "new/1/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", wrong)):
        assert cli.lookup(args)["error"]["code"] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty.encode(), "text/html", cli.ROOT + "upcoming/1")):
        assert cli.lookup(args)["error"]["code"] == 6
    data = run(args, 0, empty)
    assert not data["results"] and "No releases listed" in data["meta"]["note"]
    for bad in (empty.replace("</html>", '<a href="/detail/101/Demo">Demo</a></html>'), jazz, empty.replace("no New Zealand", "no Jazz"), empty.replace("sorry", "offline"),
                empty.replace("</html>", "<a rel = next>More releases</a></html>"),
                empty.replace("<title>", "<!--<title>").replace("</title>", "</title>-->"),
                empty.replace("</html>", "<a rel='next'></a></html>"), empty + PAGE):
        run(args, 6, bad)
    run(["new"], 6, PAGE.split("<tr>")[0].replace(">1</span>", ">0</span>") + "</tbody></table></html>")


def check_editions():
    page = PAGE.replace("Label / LP", "Label / Second Label / 2 LP").replace(" (LP)", "")
    row = run(["new"], 0, page)["results"][0]
    assert (row["label"], row["format"]) == ("Label / Second Label", "2 LP")
    for query in ("LP", "Example–Bānd Demo LP", "More Example"):
        assert run(["new", "--search", query], 0, page)["results"] == [row]
    run(["new", "--search", "Example CD"], 2, page)

    edition = PAGE[PAGE.index("<tr>"):PAGE.index("</tr>") + 5]
    second = edition.replace("/101/", "/102/").replace("Demo", "Different")
    pair = PAGE.replace(">1</span>", ">2</span>").replace(">2</span>", ">1</span>", 1)
    for old, new in (("$45.00", "$0.00"), ("details", "changed"), ("Band", "\ufffd"),
                     ("</tr>", ""), ("4/Dec", "40/Dec")):
        damaged = pair.replace(edition, edition + second.replace(old, new))
        data = run(["new"], 0, damaged)
        m = data["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["skipped"] == ["item 2 (catalogue 102)"]
        assert m["total"] == 2 and [r["catalogue_id"] for r in data["results"]] == ["101"]
        run(["new", "--search", "Different"], 6, damaged)
    raw = pair.replace(edition, edition + second).encode().replace(b"Different", b"\xff")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(raw, "text/html", cli.ROOT + "new/1/")), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)):
        assert cli.lookup(["new"])["meta"]["skipped"] == ["item 2 (catalogue 102)"]
    three = pair.replace(">2</span>", ">3</span>").replace(edition, edition + second * 2)
    data = run(["new"], 0, three)
    assert data["meta"]["skipped_count"] == 2 and data["results"][0]["catalogue_id"] == "101"
    # A damaged price does not disambiguate another copy of that catalogue ID.
    mixed = three.replace(second, second.replace("$45.00", "$0.00"), 1)
    data = run(["new"], 0, mixed)
    assert data["meta"]["skipped_count"] == 2 and [r["catalogue_id"] for r in data["results"]] == ["101"]
    run(["new", "--search", "Different"], 6, mixed)
    output = StringIO()
    with patch.object(cli, "fetch_text", return_value=damaged), redirect_stdout(output), \
            patch.object(cli.nztime, "now", return_value=datetime(2026, 12, 24)):
        assert cli.main(["new"]) == 0
    assert "Partial. Skipped 1 item 2 (catalogue 102)" in output.getvalue()


if __name__ == "__main__":
    check_editions()
    check_empty_listing()
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["edition dates", "paging", "errors"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
