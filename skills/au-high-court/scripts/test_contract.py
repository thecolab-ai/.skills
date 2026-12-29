#!/usr/bin/env python3
"""Offline judgment listing and CLI checks."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
import smoke_test
from contract_test import audit_skill



def invoke(argv, body="", failure=None, expected=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(
            cli, "fetch_text", return_value=body, side_effect=failure):
        code = cli.main([*argv, "--json"])
    data = json.loads(out.getvalue())
    assert code == expected, data
    assert data["meta"]["source_url"].startswith(cli.ROOT) and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_index():
    smoke_test.check_fixture()
    sample = smoke_test.SAMPLE.read_text(encoding="utf-8")
    args = ["--case-number", "m105/2025"]
    blank = smoke_test.SAMPLE.with_name("keywords-empty.html").read_text()
    by_case = smoke_test.SAMPLE.with_name("case-empty.html").read_text()
    empty_args = ["--keywords", "zzqxv9002"]
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        for tail in ("?items_per_page=100", "?keywords=other&items_per_page=100", "/other?keywords=zzqxv9002"):
            fetch.return_value = (blank.encode(), "text/html", cli.ROOT + tail)
            assert cli.run(empty_args)["error"]["code"] == 6
        fetch.return_value = (by_case.encode(), "text/html", cli.ROOT + "/?items_per_page=100&case_number=Z999999%2f2025")
        assert cli.run(["--case-number", "Z999999/2025"])["meta"]["total"] == 0
    empty = invoke(empty_args, blank)
    assert empty["results"] == [] and "listed" in empty["meta"]["note"]
    for query in ("view-id-judgments", "views-row-item", "Māori"):
        assert invoke(["--keywords", query], blank.replace("zzqxv9002", query))["meta"]["total"] == 0
    assert invoke(["--case-number", "Z999999/2025"], by_case)["meta"]["total"] == 0
    for flags in (["--json"], []):
        with patch.object(cli, "fetch_text", return_value=blank), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*empty_args, *flags]) == 0
        assert "No judgments listed" in out.getvalue()
    for bad in (blank.replace("</html>", "<a rel='next'>Next</a></html>"), blank.replace("facet-empty", "changed"),
                blank.replace("zzqxv9002", ""), blank.replace("</html>", "Maintenance</html>"),
                blank.replace("view-judgments", "new-view"), blank.replace("</html>", "")):
        invoke(empty_args, bad, expected=6)
    no_card = sample[:sample.index("<a class=")] + sample[sample.index("</a>") + 4:]
    zero = no_card.replace("1 - 1 of 1", "0 - 0 of 0")
    assert invoke(args, zero)["meta"]["total"] == 0
    for bad in (sample.replace("1 - 1 of 1", "0 - 0 of 0"), zero + "Maintenance", zero + "<a rel='next'>"):
        invoke(args, bad, expected=6)
    invoke(empty_args + ["--page", "2"], blank, expected=6)
    invoke([], blank.replace("zzqxv9002", ""), expected=6)
    data = invoke(args, sample)
    assert data["meta"]["paging_complete"] and data["meta"]["returned"] == 1
    assert data["results"][0]["case_numbers"] == "M105/2025"
    assert "M105%2F2025" in data["meta"]["source_url"]
    joint = sample.replace("<br />", "<br />  Second matter<br />")
    assert invoke(args, joint)["results"][0]["title"].endswith("Ltd | Second matter")
    for invalid in (["--page", "0"], ["--case-number", "HCA"], ["--keywords", " "],
                    args + ["--keywords", "farm"]):
        invoke(invalid, sample, expected=2)
    for old, new in (("hca-date-issued", "date"), ("Nov", "Bad"), ("</html>", ""),
                     ("1 of 1", "2 of 2"), ("1 of 1", "1 of 101"), ("HCA", "ABC"),
                     ("M105/2025", ""), ("/cases-and-judgments/", "//other.invalid/")):
        invoke(args, sample.replace(old, new), expected=6)
    invoke([], sample, expected=6)
    invoke(args, "", expected=6)
    partial = sample.replace("1 - 1 of 1", "101 - 101 of 101")
    invoke(args, partial, expected=6)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(partial.encode(), "text/html", data["meta"]["source_url"])):
        assert cli.run(args + ["--page", "2"])["error"]["code"] == 6
    meta = invoke(args + ["--page", "2"], partial)["meta"]
    assert meta["next_page"] is None and not meta["paging_complete"]
    assert "page=1" in meta["source_url"]
    missing = sample.replace("<strong>Date:</strong>  11 Nov 2026", "")
    item = invoke(args, missing)["results"][0]
    assert item["date"] is None and item["warnings"]
    # Some Court cards have a genuinely empty citation div, even on a multi-result case.
    blank = sample.replace("<strong>Citation:</strong>  [2026] HCA 42", "")
    blank = blank.replace("11 Nov 2026", "01 Nov 2012")
    row = blank[blank.index("<a class="):blank.index("</a>") + 4]
    pair = blank.replace("1 - 1 of 1", "1 - 2 of 2").replace(row, row + row.replace('-ltd"', '-ltd-0"'))
    items = invoke(args, pair)["results"]
    assert len(items) == 2 and all(r["citation"] is None and r["warnings"] for r in items)
    assert items[0]["date"] == "2012-11-01"
    invoke(args, pair.replace('-ltd-0"', '-ltd"'), expected=6)
    invoke(args, pair.replace('field--citation">', 'field--citation">Citation: [2012] HCA 1'), expected=6)
    invoke(args, blank.replace("field--citation", "field--other"), expected=6)
    invoke([], failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke([], failure=cli.nzfetch.FetchError("unavailable"), expected=5)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="45")
    assert invoke([], failure=limited, expected=4)["error"]["retry_after"] == "45"


def check_answers():
    sample = smoke_test.SAMPLE.read_text()
    args = ["--case-number", "M105/2025"]
    slot = '<div class="field field--hca-date-issued">'
    bench = '<div class="field field--legacy-before"><strong>Before:</strong> A CJ, B, C JJ</div>'
    nested = bench.replace("<strong>", '<div class="field field--name-field-hca-justices field__item"><strong>') + "</div>"
    for markup in (bench, nested):
        data = invoke(["--case-number", " m 105 / 2025 "], sample.replace(slot, markup + slot))
        assert data["results"][0]["justices"] == "A CJ, B, C JJ"
        assert data["results"][0]["case_numbers"] == "M105/2025"
    for markup in ("", '<div class="field field--legacy-before"> </div>'):
        assert invoke(args, sample.replace(slot, markup + slot))["results"][0]["justices"] is None
    unknown = invoke(args, sample.replace(slot, bench.replace("Before:", "Other:") + slot))["results"][0]
    assert unknown["justices"] is None and "bench" in unknown["warnings"][0]
    invoke(["--case-number", "M1 05/2025"], sample, expected=2)
    invoke(["--keywords", "“—”"], sample, expected=2)

    next_link = '<a href="?case_number=M105%2F2025&amp;items_per_page=1&amp;page=1" rel="next">Next</a>'
    paged = sample.replace("of 1 results", "of 2 results").replace("</body>", next_link + "</body>")
    with patch.object(cli, "SIZE", 1):
        assert invoke(args, paged)["meta"]["next_page"] == 2
        for bad in (paged.replace("case_number=M105%2F2025&amp;", ""), paged.replace("page=1\"", "page=2\"")):
            invoke(args, bad, expected=6)

    def keywords(term):
        body = sample.replace('value="M105/2025"', 'value=""')
        body = body.replace('name="keywords" value=""', f'name="keywords" value="{term}"')
        return invoke(["--keywords", term], body)

    assert "no exact" in keywords("“[2026] HCA 41”")["meta"]["note"].lower()
    assert "exact citation" in keywords("2026 hca 42")["meta"]["note"].lower()
    assert "exact citation" not in keywords("Ābdel–Hady O’Connell")["meta"]["note"].lower()

    card = sample[sample.index("<a class="):sample.index("</a>") + 4]
    other = card.replace('-ltd"', '-ltd-1"').replace("HCA 42", "HCA 43").replace("Farm Transparency", "Second")

    def page(*cards):
        return sample.replace(card, "".join(cards)).replace("1 - 1 of 1", f"1 - {len(cards)} of {len(cards)}")

    for bad in (other.replace("Nov", "Bad"), other.replace("field--citation", "field--other"),
                other.replace("href=", "data-href="), other.replace("HCA 43", "oops"),
                other.replace("Nov", "\ufffd")):
        data = invoke(args, page(card, bad))
        assert [r["citation"] for r in data["results"]] == ["[2026] HCA 42"]
        m = data["meta"]
        assert m["partial"] and m["returned"] == m["skipped_count"] == 1 and m["total"] == 2
        assert "Second" in m["skipped"][0] and "2" in m["skipped"][0]
        assert "skipped" in m["note"].lower()
    for conflict in (other.replace("HCA 43", "HCA 44"), other.replace('-ltd-1"', '-ltd-2"')):
        # A bad date does not erase the conflicting citation or URL.
        for duplicate in (conflict, conflict.replace("Nov", "Bad")):
            data = invoke(args, page(card, other, duplicate))
            assert data["meta"]["skipped_count"] == 2 and data["results"][0]["citation"] == "[2026] HCA 42"
            assert len(data["results"]) == 1
    split = nested.replace("A CJ, B", "A CJ,</div><div>B")
    assert invoke(args, sample.replace(slot, split + slot))["results"][0]["justices"] == "A CJ, B, C JJ"
    damaged = page(card.replace(slot, bench + slot), other.replace("Nov", "Bad"))
    with patch.object(cli, "fetch_text", return_value=damaged), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(args) == 0
        assert "A CJ, B, C JJ" in out.getvalue() and "Second" in out.getvalue()
    blank = smoke_test.SAMPLE.with_name("keywords-empty.html").read_text()
    for outage in ("<h1>Something went wrong</h1>", "502 Bad Gateway", "Search is currently down",
                   "Search service is down"):
        invoke(["--keywords", "zzqxv9002"], blank + outage, expected=6)
        invoke(args, sample + outage, expected=6)
    zero = page().replace("1 - 0 of 0", "0 - 0 of 0")
    invoke(args, zero.replace("view-id-judgments", "new-view-id-judgments"), expected=6)


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_index()
        check_answers()
        report["checks"].append("Judgment search, date, citation, paging and errors")
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
