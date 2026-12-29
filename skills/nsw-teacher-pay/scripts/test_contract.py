#!/usr/bin/env python3
"""Offline checks for dates, scale identity, conflicting fees and source errors."""
from contextlib import redirect_stdout
import io
import json
import re
from unittest.mock import patch

from smoke_test import cli, fixture, PAGE, ROOT
from contract_test import run_contract_test


def invoke(code=0, *args, page=PAGE, final=cli.URL):
    output = io.StringIO()
    reply = page if isinstance(page, Exception) else (page.encode(), "", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(output):
        assert cli.main([*args, "--json"]) == code, output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check():
    fixture()
    invoke(6, page=PAGE + "<a rel = 'NeXt' href='?page=2'>Next</a>")
    invoke(6, final=cli.URL.rsplit("/", 1)[0])
    assert invoke(final=cli.URL + "/")["results"] == invoke()["results"]
    invoke(6, final=cli.URL + "/?page=2")
    m = invoke()["meta"]
    assert m["paging_complete"] and m["latest_data"] == "2026-12-16" and m["casual_year"] == "2026"
    assert invoke(0, "--role", "STEP 7")["results"][0]["amount_aud"] == "133422"
    assert invoke(0, "--role", "principal")["meta"]["returned"] == 4
    assert invoke(0, "--role", "casual")["meta"]["returned"] == 3
    for query, label, amount, period in (
            ("Principal P5", "Principal (P5)", "236318", "year"),
            ("Cāsuāl–2", "Casual Teacher 2", "538.73", "day"),
            ("‘casual graduate’", "Casual Teacher 1", "480.43", "day"),
            ("graduate casual", "Casual Teacher 1", "480.43", "day")):
        assert invoke(0, "--role", query)["results"] == [
            dict(role=label, amount_aud=amount, per=period)]
    invoke(2, "--role", "casual 4")
    invoke(6, "--role", "casual graduate", page=PAGE.replace("$480.43", "$481.43", 1))
    # Two visible rates for one scale are ambiguous even when one matches the introduction.
    row = "<tr><td>Casual Teacher 1</td><td>$480.43</td></tr>"
    conflict = PAGE.replace(row, row + row.replace("480.43", "481.43"))
    invoke(6, "--role", "casual graduate", page=conflict)
    m = invoke(page=conflict)["meta"]
    assert m["returned"] == 14 and m["skipped_count"] == 2 and m["total"] == 16
    for args in (["--role", ""], ["--role", "Step 8"], ["--page", "2"]):
        invoke(2, *args)
    assert invoke(page=PAGE.replace("2026", "2024"))["meta"]["stale_warning"]
    for opening, closing in (("<template>", "</template>"), ("<section hidden>", "</section>"),
                             ('<div style="display: none">', "</div>")):
        hidden = PAGE.replace("<h2>"+cli.ANNUAL, opening+"<h2>"+cli.ANNUAL).replace("<h2>"+cli.END, closing+"<h2>"+cli.END)
        invoke(6, "--role", "deputy", page=hidden)
    inactive = PAGE.replace("<h2>"+cli.ANNUAL, '<div class="cmp-text" hidden><h2>'+cli.ANNUAL)
    inactive = inactive.replace("<h2>"+cli.DAILY, "</div><h2>"+cli.DAILY)
    kept = invoke(0, page=inactive)
    assert kept["meta"]["partial"] and kept["meta"]["skipped_count"] == 12
    assert [r["role"] for r in kept["results"]] == cli.CASUAL
    invoke(6, "--role", "deputy", page=inactive)
    inactive = PAGE.replace("<h2>"+cli.DAILY, '<section hidden><p><br /></p><h2>'+cli.DAILY)
    inactive = inactive.replace("<h2>"+cli.END, "</section><h2>"+cli.END)
    assert invoke(0, page=inactive)["meta"]["returned"] == 12
    for bad in ("", PAGE[:-12], PAGE + '<a rel="next">', PAGE.replace("2026", "2099"),
                PAGE.replace("+11:00", "+10:00"), PAGE.replace("2024", "2025", 1),
                PAGE.replace("Rate (daily)", "Hourly"), PAGE.replace("loading", "discount"),
                PAGE.replace("<tbody>", "<tbody hidden>")):
        invoke(6, page=bad)
    for old, new in (("$92,882", ""), ("$99,889", "$998,89"), ("$108,421", "$108,421 $108,422"),
                     ("$141,997", "<s>$141,997</s>"), ("$538.73", '<span hidden>$538.73</span>'),
                     ("$480.43", "$481.43"), ("Step 7", "Step \ufffd"), ("Casual Teacher 2", "Other")):
        m = invoke(page=PAGE.replace(old, new, 1))["meta"]
        assert m["partial"] and m["returned"] == 14 and m["skipped_count"] == 1 and m["skipped"]
    for row in re.findall(r"<tr><td>.*?</tr>", PAGE):
        for changed in ("", "<!--" + row + "-->", row.replace("<tr>", "<tr hidden>"), row+row):
            m = invoke(page=PAGE.replace(row, changed))["meta"]
            assert m["partial"] and m["returned"] == 14 and m["skipped_count"] == (2 if changed == row+row else 1)
    invoke(4, page=cli.nzfetch.Blocked("403"))
    assert invoke(4, page=cli.nzfetch.RateLimited("HTTP 429", retry_after="35"))["error"]["retry_after"] == "35"
    invoke(5, page=cli.nzfetch.FetchError("timeout"))


assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hawke’s Bay 2026–27")
assert cli.plain("Turkiye") == cli.plain("Türkiye")
assert not cli.plain(" ’ ")


def check_unreadable_match():
    import cli
    import io
    from contextlib import redirect_stdout, redirect_stderr
    from unittest.mock import patch

    page = PAGE.replace("$92,882", "", 1)
    for flags in ([], ["--json"]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "", cli.URL)), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            assert cli.main(["--role", "Step 1", *flags]) == 6
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["error"]["code"] == 6
        else:
            assert "skipped" in err.getvalue().lower()


if __name__ == "__main__":
    check_unreadable_match()
    check()
    raise SystemExit(run_contract_test(ROOT))
