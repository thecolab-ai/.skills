#!/usr/bin/env python3
"""Check register search and details against trimmed ACCC responses."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
NAME = "Venue Smart"
ENTRY = "venue-smart-pty-ltd-1"
GROUP = "freedom-furniture-australia-pty-limited"


def fixtures():
    samples = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())

    def run(key=NAME, page=None, args=None, final=None):
        data = samples[key] if page is None else page
        if args is None:
            args = ["--entry" if key in (ENTRY, GROUP) else "--query", key]

        def reply(url, **kwargs):
            if isinstance(data, Exception):
                raise data
            return data.encode(), "text/html", final or url

        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=reply) as fetch:
            result = cli.run([*args, "--json"])
            if fetch.called:
                assert fetch.call_args.kwargs["allowed_hosts"] == {cli.HOST}
                if "--entry" not in args:
                    assert "type%3Aacccgov_infringement_notice" in fetch.call_args.args[0]
            return result

    data = run()
    assert data["meta"]["total"] == 3 and data["meta"]["paging_finished"]
    assert len({r["entry_url"] for r in data["results"]}) == 3
    assert {r["date_paid"] for r in data["results"]} == {"2026-07-17"}
    assert run("Telstra")["results"][0]["date_paid"] == "2014-12-15"
    last = samples[NAME].replace("3 results, showing 1 to 3", "23 results, showing 21 to 23")
    final_page = run(page=last, args=["--query", NAME, "--page", "2"])["meta"]
    assert final_page["pages"] == 2 and final_page["partial"] and final_page["skipped_count"] == 0
    print("[PASS] fixture duplicate titles preserved, singular and second-page counts")

    row, = run(ENTRY)["results"]
    assert row["infringement_number"] == "2526/46" and row["section"].startswith("Section 61(3)")
    assert row["name"] == "Venue Smart Pty Ltd" and row["abn"] == "52 604 254 766" and "acn" not in row
    group, = run(GROUP)["results"]
    assert group["infringement_number"] == "2627/17, 2627/18"
    assert group["date_paid"] == "2026-12-21" and group["title"] == "Freedom Furniture Australia Pty Limited"
    assert group["acn"] == "051 493 764" and "abn" not in group
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
            samples[GROUP].encode(), "text/html", cli.SOURCE + "/" + GROUP)), patch("builtins.print") as output:
        assert cli.main(["--entry", GROUP]) == 0
        output.assert_any_call("ACN", "051 493 764")
    old_entry = samples[GROUP].replace('>Name<', '>Other<').replace('>ACN<', '>Other<')
    older, = run(GROUP, old_entry)["results"]
    assert "name" not in older and "acn" not in older
    print("[PASS] fixture cited sections and grouped numbers")

    for old, new in (("date-paid", "issue-date"), ("17 July 2026", "18 July 2026"),
                     ("accc-card__title", "unknown"), ("Venue Smart Pty", "V\ufffdnue Smart Pty"),
                     (ENTRY, "invalid!")):
        partial = run(page=samples[NAME].replace(old, new, 1))
        meta = partial["meta"]
        assert meta["returned"] == 2 and meta["total"] == 3 and meta["partial"]
        assert meta["skipped_count"] == 1 and "card 1" in meta["skipped"][0]
        assert meta["skipped"][0] in meta["warning"]
        assert [r["entry"] for r in partial["results"]] == ["venue-smart-pty-ltd-0", "venue-smart-pty-ltd"]
    repeated = run(page=samples[NAME].replace(ENTRY, "venue-smart-pty-ltd-0", 1))
    assert repeated["meta"]["skipped_count"] == 1 and "duplicate" in repeated["meta"]["warning"]
    assert len({r["entry"] for r in repeated["results"]}) == 2
    assert run(page=samples[NAME].replace("date-paid", "other"))["error"]["code"] == 6
    assert run(page=samples[NAME].replace("type:acccgov_infringement_notice", ""))["error"]["code"] == 6
    assert run(page=samples[NAME].replace('name="f[0]"', 'name="other"'))["error"]["code"] == 6
    stray = samples[NAME].replace("</main>", '<div class="accc-card__title">Extra entry</div></main>')
    assert run(page=stray).get("error", {}).get("code") == 6
    assert run(page=samples[NAME], args=["--query", " Venue\u00a0 Smart "])["meta"]["returned"] == 3
    print("[PASS] malformed and repeated cards isolated, missing register filter rejected")

    for key, old, new in ((NAME, 'value="Venue Smart"', 'value="Different"'), (NAME, "3 results", "22 results"),
                          (ENTRY, ENTRY, "other"),
                          (ENTRY, "Date paid", "Date issued"), (GROUP, "</html>", ""),
                          (GROUP, "2627/17, 2627/18", ""), (GROUP, "2026", "2099")):
        assert old in samples[key]
        assert run(key, samples[key].replace(old, new, 1))["error"]["code"] == 6
    assert run(page="")["error"]["code"] == 6
    print("[PASS] fixture truncated, wrong filter and changed fields")

    for args in (["--entry", "../"], ["--query", "  "], ["--page", "0"], ["--entry", ENTRY, "--page", "1"]):
        assert run(args=args)["error"]["code"] == 2
    empty = (ROOT / "tests/fixtures/empty.html").read_text()
    args = ["--query", "zqxv987654"]
    url = cli.query(args)[0]
    assert run(page=empty, args=args + ["--page", "2"])["error"]["code"] == 2
    # Beyond the last page, ACCC shows an empty range at the last page's offset.
    for summary, page_no in (("3 results, showing 1 to 0", "2"), ("381 results, showing 381 to 380", "21")):
        past = empty.replace('<div class="view-empty">',
                             f'<div class="accc-search-performance">{summary}</div><div class="view-empty">')
        assert run(page=past, args=args + ["--page", page_no])["error"]["code"] == 2
        assert run(page=past, args=args)["error"]["code"] == 6
        for bad in (past.replace("to 0", "to 1").replace("to 380", "to 381"),
                    past.replace("No public registers found.", "Unavailable")):
            assert run(page=bad, args=args + ["--page", page_no])["error"]["code"] == 6
    assert run(page=past, args=args + ["--page", "20"])["error"]["code"] == 6
    for target in (cli.SEARCH, cli.SEARCH + "?query=zqxv987654", url.split("&")[0], url + "&page=1"):
        assert run(page=empty, args=args, final=target)["error"]["code"] == 6
    first_url = cli.query(["--query", NAME])[0]
    assert run(page=last, args=["--query", NAME, "--page", "2"], final=first_url)["error"]["code"] == 6
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert run(page=missing, args=["--page", "2"])["error"]["code"] == 5
    assert run(ENTRY, page=missing)["error"]["code"] == 2
    for bad in ("<!--No public registers found.-->", "<script>No public registers found.</script>",
                "No public registers found. Unavailable", "No public registers found.<a rel='next'></a>"):
        assert run(page=empty.replace("No public registers found.", bad), args=args)["error"]["code"] == 6
    for old in ("type:acccgov_infringement_notice", "view-empty", "zqxv987654"):
        assert run(page=empty.replace(old, "other"), args=args)["error"]["code"] == 6
    visible = empty.replace('<div class="view-empty">', '<img aria-hidden="true"><div class="view-empty">')
    assert run(page=visible, args=args)["meta"]["total"] == 0
    hidden = empty.replace('<div class="view-empty">', '<section aria-hidden="true"><div class="view-empty">').replace('</div>', '</div></section>')
    assert run(page=hidden, args=args)["error"]["code"] == 6
    wrong = samples[NAME].replace('<main>', '<main><input name="f[0]" value="type:other" />')
    assert run(page=wrong)["error"]["code"] == 6
    missing.retry_after = "30"
    assert run(ENTRY, page=missing)["error"]["retry_after"] == "30"
    blank = samples[NAME].split("<article")[0].replace("3 results, showing 1 to 3", "0 results, showing 0 to 0")
    blank += "</main></html>"
    assert run(page=blank)["results"] == [] and run(page=blank)["meta"]["total"] == 0
    terse = ('<main><input name="query" value="Venue Smart">'
             '<input name="f[0]" value="type:acccgov_infringement_notice">No public registers found.</main></html>')
    assert run(page=terse)["meta"]["total"] == 0
    assert run(page=terse.replace('name="f[0]"', 'name="other"'))["error"]["code"] == 6
    assert run(page=blank.replace("0 results", "1 result"))["error"]["code"] == 6
    assert run(page=blank.replace("</main>", "Unavailable</main>"))["error"]["code"] == 6
    assert run(page=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert run(page=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = run(page=cli.nzfetch.RateLimited("HTTP 429", retry_after="45"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "45"
    print("[PASS] fixture invalid input, no results, blocked, timeout and retry delay")


def check_empty():
    import io
    from contextlib import redirect_stdout

    blank = (ROOT / "tests/fixtures/empty.html").read_bytes()
    args = ["--query", "zqxv987654"]
    url = cli.SEARCH + "?query=zqxv987654&f%5B0%5D=type%3Aacccgov_infringement_notice"
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=(blank, "text/html", url)):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No entries listed" in out.getvalue()


if __name__ == "__main__":
    check_empty()
    audit = audit_skill(ROOT)
    print(json.dumps(audit))
    if not audit["ok"]:
        sys.exit(1)
    fixtures()
