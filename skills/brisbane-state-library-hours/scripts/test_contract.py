#!/usr/bin/env python3
"""Offline coverage for regular and holiday schedules."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import REGULAR, SEASON, fixture, page, table
from contract_test import audit_skill


def check(*args, html=page(), expected=0, failure=None):
    with patch.object(cli.nzfetch, "fetch_text", return_value=html, side_effect=failure):
        with redirect_stdout(io.StringIO()) as out:
            actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == expected, data.get("error")
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if expected:
        assert data["error"]["code"] == expected and not data["results"]
    return data


if __name__ == "__main__":
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixture()
    hit = check("--space", "cafe")
    assert hit["meta"]["returned"] == 1 and hit["meta"]["notes_count"] == 2
    assert hit["results"][0]["space"] == "The Library Café"
    assert check("--space", "Anzac Square & Memorial")["meta"]["returned"] == 2
    for term in ("", " ", "unknown"):
        check("--space", term, expected=2)
    for invalid in ("35 Dec", "31 Apr", "0 Jan", "15 Foo"):
        m = check(html=page().replace("25 Dec", invalid))["meta"]
        assert m["partial"] and m["returned"] == 5 and m["notes_count"] == 1
        assert m["skipped_count"] == 1 and invalid in m["skipped"][0]["label"]
    assert not check(html=page().replace("9am – 4pm", "12 noon – 4pm"))["meta"]["partial"]
    for broken in [REGULAR.replace("7.30am – 4pm", "7.30am –"),
                   REGULAR.replace("7.30am – 4pm", "– 4pm"),
                   REGULAR.replace("<tr>", "<tr><th>Closed for maintenance</th>"),
                   REGULAR.replace("7.30am", "7.89am"), REGULAR.replace("<tr>", "<tr hidden>"),
                   REGULAR.replace("Friday", "<del>Friday</del>"), REGULAR.replace("Monday", "\ufffd"),
                   REGULAR.replace("<td>", '<td colspan="2">', 1)]:
        html = page().replace(REGULAR, broken)
        m = check(html=html)["meta"]
        assert m["partial"] and m["skipped_count"] == 1 and m["returned"] == 4
        check("--space", "cafe", html=html, expected=6)
    pair = REGULAR + REGULAR.replace("Café", "Ca’fe")
    hits = check("--space", "ca'fe", html=page().replace(REGULAR, pair))
    assert [r["space"] for r in hits["results"]] == ["The Library Café", "The Library Ca’fe"]
    repeated = check(html=page().replace(REGULAR, REGULAR * 2))
    assert repeated["meta"]["skipped_count"] == 2
    assert check(html=page().replace("<td>Closed</td>", "", 1))["meta"]["skipped_count"] == 1
    assert check(html=page().replace(table("h2", cli.SEASON, SEASON), ""))["meta"]["partial"]
    assert check(html=page().replace("</main>", "<p>Building closed</p></main>"))["meta"]["warnings"]
    level = table("h4", "Level 1", REGULAR)
    for bad in ["", page().replace(level, f'<div class="free-text text-restricted" hidden>{level}</div>'),
                page()[:-10], page().replace("Exceptional dates", "Other"),
                page().replace("2–3 Jan", "1–4 Jan"), page().replace("1 Jan", "30 Feb"),
                page().replace("2–3 Jan", "4–2 Jan"), page().replace("<tbody>", "<tbody hidden>"),
                page().replace("</html>", '<a rel="next">Next</a></html>'),
                page().replace("</html>", "<!--><a rel='next' href='/more'>Next</a>--></html>"),
                page().replace("</html>", "<a class='next' href='/visit/opening-hours/2'>2</a></html>")]:
        check(html=bad, expected=6)
    check(expected=4, failure=cli.nzfetch.Blocked("403"))
    check(expected=5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(expected=4, failure=cli.nzfetch.RateLimited("429", retry_after="35"))
    assert limited["error"]["retry_after"] == "35"
    print(json.dumps(audit))
