#!/usr/bin/env python3
"""Verify disruption filters, incomplete pages and network errors offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import PAGE, NOTICE, NOW, fixtures

SHOW = ("--notice", "stop-closure-stop-w1-currie-st-south-side-from-tuesday-29-december-2026")


def check(code, *argv, page=PAGE, failure=None):
    out = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, patch.object(
        cli.nzfetch, "fetch_text", return_value=page, side_effect=failure
    ), redirect_stdout(out):
        clock.now.return_value = NOW
        assert cli.main([*argv, "--json"]) == code, out.getvalue()[:360]
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"].startswith("https://")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


if __name__ == "__main__":
    audit = audit_skill(Path(__file__).resolve().parents[1])
    assert audit["ok"], audit
    fixtures()
    data = check(0)
    assert data["meta"]["missing_public_links"] == 1
    assert data["results"][1]["start_date"] == "2026-12-23"
    assert data["results"][1]["slug"].endswith("2027")
    filtered = check(0, "--route", "j1", "--text", "currie")
    assert filtered["meta"]["returned"] == 1 and filtered["results"][0]["listed_as"] == "future"
    check(2, "--route", "17")
    check(2, "--text", "unknown")
    check(2, "--notice", "../other")
    check(2, *SHOW, "--route", "171")
    notice = check(0, *SHOW, page=NOTICE)
    assert notice["meta"]["latest_data"] == "2026-12-23T15:25:00"
    assert notice["meta"]["source_url"] == cli.BASE + SHOW[1]
    unedited = NOTICE.replace("<strong>Last updated:</strong> Wednesday 23 December 2026 3:25 PM", "")
    original = check(0, *SHOW, page=unedited)
    row, = original["results"]
    assert row["updated_local"] is None
    assert row["published_local"] == original["meta"]["latest_data"] == "2026-12-23T14:52:00"
    assert row["notice_lines"] == notice["results"][0]["notice_lines"]
    feedback = ('<form id="form_feedback" class="feedback-form feedback-form--active" method="post" novalidate="">'
                '<div class="page_useful">&nbsp;</div></form>')
    with_feedback = unedited.replace("<strong>Published:", feedback + "<strong>Published:")
    assert check(0, *SHOW, page=with_feedback)["results"] == [row]
    check(6, *SHOW, page=with_feedback.replace("form_feedback", "other"))
    check(6, *SHOW, page=with_feedback.replace('page_useful">&nbsp;', 'page_useful">Unexpected'))
    check(6, *SHOW, page=unedited.replace("2:52 PM", "11:52 PM"))
    check(6, *SHOW, page=NOTICE.replace("Wednesday 23 December 2026 3:25 PM", ""))
    line = next(line for line in NOTICE.splitlines() if "Stop W2" in line)
    for wrapper in ("<div hidden>{}</div>", "<del>{}</del>", '<p style="display: none">{}</p>'):
        check(6, *SHOW, page=NOTICE.replace(line, wrapper.format(line)))
    commented = check(0, *SHOW, page=NOTICE.replace(line, "<!--" + line + "-->"))
    assert commented["results"][0]["notice_lines"] == row["notice_lines"][:1]
    check(6, *SHOW, page=NOTICE.replace(line, "<!--" + line))
    commented_card = PAGE.replace("<li ", "<!-- <li ", 1).replace("</li>", "</li> -->", 1)
    check(6, page=commented_card.replace("All (4)", "All (3)"))
    check(6, page=commented_card.replace("-->", ""))
    for withdrawn in (commented_card, PAGE.replace(" class=", " hidden class=", 1),
                      PAGE.replace("<li ", "<li hidden ", 1),
                      PAGE.replace("<li ", "<li aria-hidden=true ", 1),
                      PAGE.replace(" class=", ' aria-hidden="true" class=', 1),
                      PAGE.replace(" class=", ' style="display: none" class=', 1),
                      PAGE.replace(" to Thursday 24 December 2026", " to ", 1)):
        partial = check(0, page=withdrawn)
        assert partial["results"] == data["results"][1:]
        assert partial["meta"]["partial"] and partial["meta"]["skipped_count"] == 1
        assert partial["meta"]["skipped"][0].startswith("Current listing 1")
        check(6, "--route", "171", page=withdrawn)
    for bad in (PAGE.replace("171,171A", "171,171,171A"), PAGE.replace("<p>Wednesday", "<p>unknown", 1),
                PAGE.replace("2026 to Thursday 24 December 2026", "2026 to Thursday 24 December 2015"),
                PAGE.replace("Stop closure", "�", 1)):
        m = check(0, page=bad)["meta"]
        assert m["returned"] == 3 and m["partial"] and m["skipped_count"] == 1
        assert data["results"][0]["url"] in m["skipped"][0]
        check(6, "--route", "171", page=bad)
    assert check(0, page=PAGE.replace("Wednesday", "Thursday"))["meta"]["skipped_count"] == 2
    assert check(0, page=PAGE.replace("https://www", "https://other"))["meta"]["skipped_count"] == 3
    repeated = PAGE.replace(data["results"][0]["url"], data["results"][1]["url"])
    assert check(0, page=repeated)["results"] == data["results"][2:]
    for bad in ("", PAGE[:-12], PAGE.replace("All (4)", "All (7)"), PAGE.replace(
        "Future disruptions (1)", "Future disruptions (2)"),
        PAGE.replace("data-service-routes-affected", "routes"),
        PAGE.replace("</html>", '<a rel="next">Next</a></html>')):
        check(6, page=bad)
    for bad in (NOTICE.replace("Published:", ""), NOTICE.replace("3:25 PM", "1:25 PM"),
                NOTICE.replace("</p>", ""), NOTICE.replace("Last updated:", "Archive")):
        check(6, *SHOW, page=bad)
    assert "home connection" in check(4, failure=cli.nzfetch.Blocked("403"))["error"]["message"]
    check(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = check(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="50"))
    assert limited["error"]["retry_after"] == "50"
    print(json.dumps(audit))
