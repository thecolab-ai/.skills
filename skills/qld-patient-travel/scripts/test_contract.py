#!/usr/bin/env python3
"""Check published PTSS amount wording, conditions, exemptions and failure paths."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    html = (ROOT / "tests/fixtures/rates.html").read_text(encoding="utf-8")

    def run(*args, expected=0, source=html):
        with patch.object(cli.nzfetch, "fetch_text", side_effect=[source]):
            result = cli.lookup(list(args))
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result.get("error", {}).get("code", 0) == expected, result
        if expected:
            assert not result["results"]
        return result

    full = run()
    m = full["meta"]
    assert m["returned"] == m["total"] == 4 and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == "2026-07-01" and m["currency"] == "AUD"
    travel = run("travel")
    fare, car = travel["results"]
    assert "lowest available discount fare" in fare["subsidy_amount"]
    assert "$0.45 per km" in car["subsidy_amount"] and "toll-free" in car["subsidy_amount"]
    assert "closest public hospital" in car["subsidy_amount"] and "nearest available" in car["subsidy_amount"]
    notes = travel["meta"]["conditions"]["travel"]
    assert "50 kilometres" in notes["terminal"] and "Exactly 50 km" in notes["boundary"]
    assert len(notes["exclusions"]) == 5 and "parking" in notes["exclusions"][3]
    assert "escort" in notes["exclusions"][4] and "will not receive" in notes["facility_booking"]
    stay = run("accommodation")
    assert [r["subsidy_amount"] for r in stay["results"]] == ["Up to $70 per night", "$10 per night"]
    stay_notes = stay["meta"]["conditions"]["accommodation"]
    assert "family or friends" in stay_notes["private"] and "GST" in stay_notes["gst"]
    assert "Approved escorts" in stay_notes["inpatient"]
    run("bus", expected=2)
    for source in ("", html[:-16], html + '<a rel="next">', html.replace("Subsidy amount", "Estimate"),
                   html.replace("50km", "80km"), html.replace("Approved escorts", "Others"),
                   html.replace("1 July 2026", "1 July 2099"), html.replace("parking", "other")):
        run(expected=6, source=source)
    for before, after in (
        ('<table id="table10157"', '<table hidden id="table10157"'),
        ("<tbody>", '<tbody style="display: none">'),
        ("<thead>", '<thead aria-hidden="true">'),
        ("fewer than 50km", "<del>fewer than 50km</del> fewer than 40km"),
        ("50&nbsp;kilometres", '<span style="text-decoration: line-through">50&nbsp;kilometres</span>'),
        ("Approved escorts", "<s>Approved escorts</s>"),
        ("<p>If patients book", "<p hidden>If patients book"),
    ):
        assert before in html
        run(expected=6, source=html.replace(before, after))
    accordion = html.replace('<table id="table10157"',
                             '<div class="accordion-collapse collapse " hidden="until-found"><table id="table10157"')
    accordion = accordion.replace("</table>\n<h3>What", "</table></div>\n<h3>What")
    assert run(source=accordion)["results"] == full["results"]
    old = run(source=html.replace("1 July 2026", "1 July 2001"))
    assert "over a year old" in old["meta"]["warning"]
    for change in ("", "TBC", "<del>0.45</del>", "�"):
        meta = run(source=html.replace("0.45", change))["meta"]
        assert meta["partial"] and meta["returned"] == 3 and meta["skipped_count"] == 1
        assert "Private motor" in meta["skipped"][0]["item"]
    assert run(source=html.replace("Up to ", ""))["meta"]["skipped_count"] == 1
    for pos, amount in enumerate(("70", "10")):
        marked = html.replace(amount + " per night", amount + '<sup class="note">1</sup> per night')
        check = run(source=marked)
        assert check["meta"]["partial"] and check["meta"]["skipped_count"] == 1
        assert check["meta"]["skipped"][0]["item"] == stay["results"][pos]["item"]
        assert check["results"] == travel["results"] + [stay["results"][1 - pos]]
    for style in ("text-decoration:line-through", "display:none", "visibility: hidden"):
        marked = html.replace("&#36;70", f'<span style="{style}">&#36;70</span>')
        check = run(source=marked)
        assert check["meta"]["partial"] and check["meta"]["skipped_count"] == 1
        assert check["meta"]["skipped"][0]["item"] == "Commercial accommodation"
        assert check["results"] == travel["results"] + stay["results"][1:]
    run("accommodation", expected=6, source=html.replace("per night", "per day"))
    run(expected=4, source=cli.nzfetch.Blocked("403"))
    run(expected=5, source=cli.nzfetch.FetchError("timeout"))
    limit = run(expected=4, source=cli.nzfetch.RateLimited("HTTP 429", retry_after="90"))
    assert limit["error"]["retry_after"] == "90"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
