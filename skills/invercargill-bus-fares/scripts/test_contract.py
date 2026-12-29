#!/usr/bin/env python3
"""Check fare and trial coverage offline."""
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from smoke_test import FARES, TRIAL, checks
from contract_test import audit_skill


def invoke(code, fares=FARES, trial=TRIAL, args=(), first=cli.URL, second=cli.TRIAL, human=False):
    output = io.StringIO()
    replies = [(page.encode(), "text/html", url) if isinstance(page, str) else page
               for page, url in ((fares, first), (trial, second))]
    with (patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies) as fetch,
          patch.object(cli.nztime, "now", return_value=datetime(2027, 3, 14)),
          patch.object(cli.time, "sleep") as pause, redirect_stdout(output), redirect_stderr(io.StringIO())):
        assert cli.main(list(args) if human else [*args, "--json"]) == code, output.getvalue()
    if human:
        return output.getvalue()
    data = json.loads(output.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["error"]["code"] == code and not data["results"]
    if fetch.call_count == 2:
        pause.assert_called_once_with(7)
        assert fetch.call_args.args[0] == cli.TRIAL
    return data


def hostile():
    checks()
    data = invoke(0)
    assert data["meta"]["total"] == 9 and data["meta"]["paging_complete"]
    assert data["results"][1]["trial_ended"] and "past" in data["meta"]["warning"]
    invoke(2, args=["unknown"])
    for a, b in (("2 January 2027", "9 January 2027"), ("Bus fares", "Hours"),
                 ("<td>", "<th>"), ("<h1>Hop on Saturdays", "<h1>Maintenance"),
                 ("</html>", ""), ("</html>", '<a rel="next">Next</a></html>')):
        invoke(6, trial=TRIAL.replace(a, b))
    for a, b in (("Bee Card", "Cash"), ("Tag on", "Tap"), ("one hour", ""), ("</article>", ""),
                 ("Bus fares", "Other page"), ("<td>", "<td rowspan='2'>")):
        invoke(6, fares=FARES.replace(a, b))
    invoke(6, fares="<title>Service unavailable</title>" + FARES)
    invoke(6, first=cli.TRIAL)
    invoke(6, second=cli.TRIAL + "?page=2")
    invoke(6, second="https://www.icc.govt.nz/")
    invoke(0, first=cli.URL + "/", second=cli.TRIAL + "/")
    invoke(6, fares="")
    invoke(4, fares=cli.nzfetch.Blocked("403"))
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405")
    refusal.status = 405
    assert "home" in invoke(4, trial=refusal)["error"]["message"]
    assert invoke(5, trial=cli.nzfetch.FetchError("timeout"))["meta"]["source_url"] == cli.TRIAL
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert invoke(4, trial=limited)["error"]["retry_after"] == "120"


def answers():
    fares = FARES.replace("13&#8211;18", "13-18").replace("Adults", "“Ādults”")
    data = invoke(0, fares="<h3>Online services temporarily unavailable</h3>" + fares)
    regular, special = data["results"]
    assert not regular["skipped"] and regular["rows"][2]["passenger"] == "“Ādults” (ages 19–59)"
    assert [a["answer"] for a in special["faq"]] == [
        "Residents & visitors.", "Scheduled services.", "Unlimited rides.",
        "Regular Saturday routes.", "Yes. Separate programmes."]
    assert "Unlimited rides." in invoke(0, human=True)
    assert not invoke(0, trial=TRIAL.split("<section")[0] + "</html>")["results"][1]["faq"]
    damaged = invoke(0, trial=TRIAL.replace("Unlimited rides.", ""))
    assert len(damaged["results"][1]["faq"]) == 4 and "Skipped 1: FAQ (Can I catch" in damaged["meta"]["warning"]
    invoke(6, trial=TRIAL.replace("no need", "� need"))
    for old, new in (("$3.50", ""), ("Adults", "Senior"), ("$3.50", "TBC"), ("<td>$3.50</td>", "")):
        partial = invoke(0, fares=FARES.replace(old, new))
        assert len(partial["results"][0]["rows"]) == 5 and partial["meta"]["total"] == 8
        assert "Skipped 1" in partial["meta"]["warning"] and "Adults" in partial["meta"]["warning"]
    for old, new in (("Saturday, 26 December", "Saturday, 25 December"),
                     ("no bus services", "free"), ("Boxing Day", "Box�ng Day")):
        partial = invoke(0, trial=TRIAL.replace(old, new, 1))
        assert [r["date"] for r in partial["results"][1]["rows"]] == ["2026-12-19", "2027-01-02"]
        assert "Skipped 1" in partial["meta"]["warning"] and "2026-12-26" in partial["meta"]["warning"]
    duplicate = TRIAL.replace("Saturday, 26 December", "Saturday, 19 December")
    conflict = invoke(0, trial=duplicate)
    assert [r["date"] for r in conflict["results"][1]["rows"]] == ["2027-01-02"]
    assert "Skipped 2" in conflict["meta"]["warning"] and "2026-12-26" in conflict["meta"]["warning"]
    extra = "<tr><td>Stray</td><td>Unknown</td></tr>"
    result = invoke(0, fares=FARES.replace("<tbody>", "<tbody>" + extra),
                    trial=TRIAL.replace("<tbody>", "<tbody>" + extra))
    assert result["meta"]["total"] == 9 and result["meta"]["warning"].count("Stray") == 2
    assert result["results"][1]["rows"][-1]["date"] == "2027-01-02"
    invoke(6, trial=TRIAL.replace("2 January 2027", "3 January 2027"))
    invoke(6, trial=TRIAL.replace("2 January 2027", "12 December 2026"))
    combined = invoke(0, fares=FARES.replace("$1.75", "TBC"), trial=TRIAL.replace("Free travel", ""))
    assert "Skipped 4" in combined["meta"]["warning"] and combined["meta"]["total"] == 5
    assert "2026-12-19" in combined["meta"]["warning"] and "unknown" in combined["meta"]["warning"]


def check_table_variants():
    regular = invoke(0, fares=FARES.replace("one hour", "60 minutes"))["results"][0]
    assert "60 minutes" in regular["conditions"]
    details = TRIAL.replace("<p>Separate programmes.", '<p class="detail">Separate programmes.')
    assert invoke(0, trial=details)["results"][1]["faq"][-1]["answer"] == "Yes. Separate programmes."
    for link in ('<a href="?page=2">2</a>', '<link rel = "next" href="/page/2/">'):
        invoke(6, trial=TRIAL.replace("</html>", link + "</html>"))
    invoke(6, fares=FARES.replace("<article>", "<article><p>Bus fares temporarily unavailable</p>"))


if __name__ == "__main__":
    check_table_variants()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        hostile()
        answers()
        report["checks"].extend(["trial coverage", "payment columns", "partial failure"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
