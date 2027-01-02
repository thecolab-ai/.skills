#!/usr/bin/env python3
"""Offline checks on trimmed Ministry pages."""
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
FIXTURES = SKILL / "tests/fixtures"
TEACHERS = (FIXTURES / "directory-teachers.html").read_text(encoding="utf-8")
SCHOLARSHIP = (FIXTURES / "scholarship.html").read_text(encoding="utf-8")
TWO = (FIXTURES / "two-rounds.html").read_text(encoding="utf-8")
GUIDANCE = (FIXTURES / "guidance.html").read_text(encoding="utf-8")


def read(args, pages):
    """Run with each address answered by the last page whose name it ends with."""
    def answer(url, **_kw):
        body = next(page for end, page in pages.items() if url.endswith(end))
        if isinstance(body, Exception):
            raise body
        return body.encode(), "text/html", url
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=answer):
        return cli.run(args)


OTHER = TEACHERS.replace("Guidance Counsellor Training", "Kupe").replace("Primary Teachers", "Area Principals").replace("href=\"/", "href=\"/other/")
ALL = {"teachnz-scholarships": OTHER, "awards-principals": OTHER.replace("/other/", "/more/").replace("Kupe", "Rural"),
       "primary-teachers-study-award": TWO, "primary-teachers-sabbatical": SCHOLARSHIP,
       "guidance-counsellor-training-study-award": GUIDANCE, "": TEACHERS}


def fixtures():
    out = read(["rounds", "teachers"], ALL)
    two, one, guidance = out["results"]
    assert [r["title"] for r in two["rounds"]] == ["Secondary Teachers' Study Award 2027", "Secondary Teachers' Study Support Grant 2027"]
    award, grant = two["rounds"]
    assert award["award_year"] == 2027 and award["applications_open"] == "2026-04-01" and award["applications_close"] == "2026-04-30"
    assert award["facts"]["Number of awards available"] == "75 FTTE" and grant["facts"]["Number of support grants available"] == "100"
    assert any("up to NZD$500" in line for line in two["amounts_as_published"])
    row, = one["rounds"]
    assert row["applications_open"] == "2026-08-03" and row["applications_close"] == "2026-08-31" and row["award_year"] is None
    assert row["facts"]["Allowance"] == "NZD$10,000 over duration of study" and row["facts"]["Fees"] == "Paid"
    assert one["bonding"][0]["values"][3][1] == "Teach for 3 years in the 5 years after completing study"
    assert one["application_notices"][0].startswith("Applications are now closed.")
    assert guidance["rounds"][0]["facts"]["Notification date"] == "Mid-November 2026"
    info = out["meta"]
    assert not info["partial"] and info["listed"] == info["returned"] == 3 and info["latest_data"] == "2026-10-21"


def show_leaves_people_out():
    out = read(["show", "GUIDANCE counsellor"], ALL)
    text = json.dumps(out)
    assert "example.person" not in text and "Contact omitted" in text and "Massey University" in text
    story = json.dumps(read(["show", "primary teachers sabbatical"], ALL))
    assert "story" not in story and "New Zealand citizen" in story


def names():
    assert read(["show", "study award"], ALL)["error"]["code"] == 2  # two programmes
    missing = read(["show", "astronaut"], ALL)["error"]
    assert missing["code"] == 2 and "Guidance Counsellor" in missing["message"]
    for args in (["show", " "], ["rounds", "pilots"], ["list", "--group", "pilots"], ["list", "--group="], ["rounds"]):
        assert read(args, ALL)["error"]["code"] == 2, args
    exact = read(["show", "Primary Teachers\u2019 Study Award"], ALL)
    assert exact["results"][0]["group"] == "teachers" and exact["meta"]["other_matches"] == []
    assert len(read(["list", "--group", "teachers"], ALL)["results"]) == 3


def dates():
    assert cli.span("20 December 2026 to 5 January 2027") == ("2026-12-20", "2027-01-05")
    assert cli.span("20 December to 5 January 2027") == (None, None)  # which year opens is not stated
    assert cli.span("Opens soon") == (None, None) and cli.one_date("September 2026") is None
    # Wording that is not a plain date stays as published.
    odd = read(["rounds", "teachers"], {**ALL, "primary-teachers-sabbatical": SCHOLARSHIP.replace("3 August to 31 August 2026", "To be confirmed")})
    row, = odd["results"][1]["rounds"]
    assert row["applications_close"] is None and row["facts"]["Application period"] == "To be confirmed"


def failures():
    for damaged in (TEACHERS.replace("href=", "lost=", 1), TEACHERS.replace("featured-article__title", "lost", 1)):
        out = read(["list", "--group", "teachers"], {"": damaged})
        assert out["meta"]["partial"] and out["meta"]["skipped"] == 1 and len(out["results"]) == 2
    assert read(["list", "--group", "teachers"], {"": TEACHERS.replace("href=", "lost=")})["error"]["code"] == 6
    blocked = cli.nzfetch.Blocked("blocked")
    limited = cli.nzfetch.RateLimited("429", retry_after="45")
    # One bad page does not lose the others.
    for bad in (blocked, cli.nzfetch.FetchError("timeout"), SCHOLARSHIP[:900], "<html><main><h1>x</h1></main></html>"):
        out = read(["rounds", "teachers"], {**ALL, "primary-teachers-sabbatical": bad})
        assert len(out["results"]) == 2 and out["meta"]["partial"] and out["meta"]["skipped"] == 1
        assert out["meta"]["skipped_items"][0]["name"] == "Primary Teachers' Sabbatical"
    out = read(["rounds", "teachers"], {**ALL, "primary-teachers-sabbatical": limited})
    assert len(out["results"]) == 1 and out["meta"]["skipped"] == 2
    for bad, code in ((blocked, 4), (limited, 4), (cli.nzfetch.FetchError("timeout"), 5), (TEACHERS[:-20], 6),
                      (TEACHERS.replace("featured-article", "changed"), 6)):
        out = read(["rounds", "teachers"], {"": bad})
        assert out["results"] == [] and out["error"]["code"] == code
        assert out["error"].get("retry_after") == ("45" if bad is limited else None)
    # A name not found while a directory is down is not "no such programme".
    down = {**ALL, "teachnz-scholarships": cli.nzfetch.FetchError("timeout")}
    assert read(["show", "huarau"], down)["error"]["code"] == 5


def text_output():
    with patch.object(cli, "run", return_value=read(["rounds", "teachers"], {**ALL, "primary-teachers-sabbatical": cli.nzfetch.Blocked("no")})):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            assert cli.main(["rounds", "teachers"]) == 0
    assert "PARTIAL: 1 not read" in out.getvalue() and "75 FTTE" in out.getvalue()


if __name__ == "__main__":
    for check in (fixtures, show_leaves_people_out, names, dates, failures, text_output):
        check()
    raise SystemExit(run_contract_test(SKILL))
