#!/usr/bin/env python3
"""Check ACT school table and surrounding notices offline."""
import io
import json
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def invoke(code, body=SAMPLE, suburb="florey", final=cli.URL):
    out = io.StringIO()
    reply = body if isinstance(body, Exception) else (body.encode(), "text/html", final)
    with redirect_stdout(out), patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]):
        assert cli.main([suburb, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_partial():
    intro = "<p><a>Specialist schools</a> and&nbsp;<a>early childhood schools</a> do not use PEAs.</p>"
    assert "early childhood schools do not use PEAs." in invoke(0, intro + SAMPLE)["meta"]["warning"]
    styled = intro.replace("<p>", '<p class="note">').replace("do not", "<strong>do not</strong>")
    assert "early childhood schools do not use PEAs." in invoke(0, styled + SAMPLE)["meta"]["warning"]
    assert invoke(0, SAMPLE.replace("<tbody>", '<tbody class="entries">'))["results"] == invoke(0)["results"]
    invoke(6, SAMPLE.replace("</tbody>", "<td>Missing suburb</td></tbody>"))
    for bad in ("<del>Belconnen High School</del>", "Belconnen &#xfffd; School"):
        invoke(6, SAMPLE.replace("Belconnen High School", bad))
    damaged = SAMPLE.replace('headers="PEATabler1c2"', 'headers="unknown"', 1)
    data = invoke(0, damaged, "Hall")
    assert data["meta"]["skipped"] == ["row 1 (Florey)"] and data["meta"]["total"] == 1
    invoke(6, damaged, "Florey")
    invoke(6, damaged, "missing")
    for bad in ("", "Unreadable\ufffd"):
        page = SAMPLE.replace("Whitlam\n</td>", "Hāll\n</td>").replace("Evelyn Scott School</a></p>", bad + "</a></p>")
        data = invoke(0, page, "Hall")
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and meta["skipped"] == ["Hāll"] and not meta["complete"]
        assert meta["total"] == 2 and meta["returned"] == 1 and data["results"][0]["suburb"] == "Hall"
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(page.encode(), "text/html", cli.URL)), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(["Hall"]) == 0
        assert "Skipped | 1 | Hāll" in out.getvalue()


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    invoke(6, SAMPLE + '<a href="?page=2">Next</a>')
    check_partial()
    data = invoke(0)
    assert data["meta"]["latest_data"] == "2026-08-12" and data["meta"]["suburbs_in_table"] == 3
    assert data["meta"]["school_years"] == [2026, 2027]
    assert "May 2026" in data["results"][0]["changes_mentioning_suburb"][0]["text"]
    assert "Historical" in cli.parse(SAMPLE, "Hall", date(2028, 1, 1))["meta"]["warning"]
    assert cli.key("O’Connor") == cli.key("o'connor")
    both = invoke(0, SAMPLE.replace("Whitlam\n</td>", "Hāll\n</td>"), "Hall")
    assert {r["suburb"] for r in both["results"]} == {"Hāll", "Hall"}
    invoke(0, final=cli.URL + "/#PEATable")
    invoke(6, final=cli.URL + "?page=2")
    invoke(6, final=cli.URL.rsplit("/", 1)[0])
    invoke(6, SAMPLE + '<link rel="next" href="?page=2">', suburb="Flore")
    invoke(6, SAMPLE + '<a href="?page=2" rel="nofollow next">Next</a>', suburb="Flore")
    invoke(6, SAMPLE.replace("<table ", "<!--<table ").replace("</table>", "</table>-->"))
    invoke(2, suburb="Flore")
    invoke(2, suburb=" ")
    for bad in ("", SAMPLE[:-42], SAMPLE + SAMPLE, SAMPLE.replace("Schools</th>", "New</th>"),
                SAMPLE.replace("12 August", "32 August"), SAMPLE.replace("High school", "Secondary"),
                SAMPLE.replace("Belconnen High School", ""), SAMPLE.replace("act-h5", "act-h6", 1),
                SAMPLE.replace("Whitlam\n</td>", "Hall\n</td>")):
        invoke(6, bad)
    invoke(4, cli.nzfetch.Blocked("challenge"))
    invoke(5, cli.nzfetch.FetchError("connection"))
    assert invoke(4, cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))["error"]["retry_after"] == "60"
    report["checks"].extend(["suburb_table", "change_notices", "school_years", "network"])
    print(json.dumps(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    raise SystemExit(main())
