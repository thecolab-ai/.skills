#!/usr/bin/env python3
"""Check admission and heritage sailing groups, conditions and failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/admission.html").read_text(encoding="utf-8")


def offline(*args, page=PAGE):
    with patch.object(cli, "fetch_text", return_value=page):
        return cli.lookup([*args, "--json"])


def fixtures():
    data = offline()
    meta = data["meta"]
    assert meta["returned"] == meta["total"] == len(data["results"]) == 13
    assert meta["regular_hours"] == dict(open="9am", close="6pm", final_entry="4:30pm", daily_except="Sample Day")
    assert meta["family_groups"] == "two adults and one child" and meta["family_pass_excludes"] == "Test Boat"
    assert meta["child_ages"] == "6 - 14 years" and meta["free_through_age"] == 5
    assert "all children at all times" in meta["child_supervision"]
    assert meta["heritage_sailing_includes_entry"] and not meta["partial"] and meta["paging_complete"]
    for group, ticket, prices in [("resident", "entry", ["Free"]),
                                  ("visitor", "entry", ["$19", "$15.50", "$7", "$44"]),
                                  ("resident", "sailing", ["$25", "$17", "$8", "$66"]),
                                  ("visitor", "sailing", ["$55", "$42", "$24", "$110"])]:
        result = offline("--audience", group, "--ticket", ticket)
        assert [r["price_nzd"] for r in result["results"]] == prices


def details():
    page = PAGE.replace("proof of address</li>", "proof of address such as a test card</li>").replace(
        "proof of their status</li>", "proof of their status e.g. example ID</li>"
        "<li>Pre–bookings of admission is only available for groups of 12 or more</li>")
    data = offline("--audience", "‘Vīsitor’", "--ticket", "ENTRY", page=page.replace(" - ", " – "))
    meta = data["meta"]
    assert meta["returned"] == 4 and meta["child_ages"] == "6 – 14 years"
    assert meta["proof_details"][0].endswith("test card") and meta["proof_details"][1].endswith("example ID")
    assert meta["admission_prebooking_min_group"] == 12
    assert offline()["meta"]["admission_prebooking_min_group"] is None
    assert offline(page=page.replace("12 or more", "under 12"))["error"]["code"] == 6
    with patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
        assert cli.main([]) == 0
    assert "test card" in out.getvalue() and "groups of 12 or more" in out.getvalue()
    damaged = offline(page=page.replace("$17", "$1�"))
    assert damaged["meta"]["returned"] == 12 and "Seniors/Students" in damaged["meta"]["skipped"][0]


def hostile():
    outage = PAGE.replace("<main>", "<main><p>Service unavailable</p>", 1)
    assert offline(page=outage)["error"]["code"] == 6
    script = PAGE.replace("<main>", "<main><script>message='Service unavailable'</script>", 1)
    assert offline(page=script)["meta"]["returned"] == 13
    conflict = PAGE.replace("$25</li>", "$25</li><li>Adults $35</li>")
    data = offline("--audience", "resident", "--ticket", "sailing", page=conflict)
    assert data["meta"]["skipped_count"] == 2
    assert [r["price_nzd"] for r in data["results"]] == ["$17", "$8", "$66"]
    for bad in (PAGE.replace("<ul>", "<ul hidden>", 1),
                PAGE.replace("<ul>", '<ul style="display: none">'),
                PAGE.replace("<ul>", "<ul hidden>").replace("<ul hidden>", "<ul>", 3)):
        assert offline(page=bad).get("error", {}).get("code") == 6
    for args in (["--ticket", "tour"], ["--audience", "aucklander"], ["--page", "2"]):
        assert offline(*args)["error"]["code"] == 2
    paged = PAGE.replace("</html>", "<a rel='nofollow next' href='?start=25'>Next</a></html>")
    assert offline(page=paged)["error"]["code"] == 6
    tagged = PAGE.replace("<li>Adults", '<li class="updated">Adults', 1)
    assert offline("--audience", "visitor", "--ticket", "entry", page=tagged)["results"] == offline(
        "--audience", "visitor", "--ticket", "entry")["results"]
    assert offline(page=tagged)["meta"]["returned"] == 13
    for bad in ("", PAGE[:-8], PAGE.replace("final entry", "first entry"), PAGE.replace("FREE", "paid"),
                PAGE.replace("Residents Heritage", "Visitors Heritage"), PAGE.replace("do not", "do"),
                PAGE.replace("supervising adult", "guide"),
                PAGE.replace("proof of their status", "no evidence"), PAGE.replace("</ul>", "", 1),
                PAGE.replace("<footer>", '<footer><a rel="next">Next</a>')):
        assert offline(page=bad)["error"]["code"] == 6
    for bad in (PAGE.replace("<li>Adults", '<li class="line-through">Adults', 1),
                PAGE.replace("<li>Seniors/students $17", "<li hidden>Seniors/students $17"),
                PAGE.replace("$17", "TBC"), PAGE.replace("$17", "<del>$17</del>"),
                PAGE.replace("<li>Seniors/students $17</li>", ""), PAGE.replace("Seniors/students $17", "")):
        data = offline(page=bad)
        meta = data["meta"]
        assert meta["skipped_count"] == 1 and meta["partial"] and meta["total"] is None
        assert "Residents Heritage Sailing" in meta["skipped"][0] and meta["returned"] == 12
        assert data["results"][-1]["price_nzd"] == "$110"
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli, "fetch_text", side_effect=exc):
            result = cli.lookup([])
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


def check_redirects():
    url = cli.SOURCE_URL
    equivalent = url + "/"
    body = PAGE.replace(url, equivalent)
    for final, code in ((equivalent, 0), (url.rsplit("/", 1)[0], 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body.encode(), "text/html", final)):
            data = cli.lookup([])
            assert data.get("error", {}).get("code", 0) == code
            assert bool(data["results"]) == (code == 0)


if __name__ == "__main__":
    check_redirects()
    report = audit_skill(ROOT)
    fixtures()
    details()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
