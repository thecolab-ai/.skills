#!/usr/bin/env python3
"""Offline checks: the real register and two notices, odd rows, failures and the repository contract."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402

REGISTER, TAKEN, INTENDED = ((ROOT / "tests/fixtures" / name).read_text(encoding="utf-8")
                             for name in ("register.html", "notice-2026119.html", "notice-2026118.html"))


def call(*args, page, code=0, as_json=True):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=page if isinstance(page, list) else [page]), redirect_stdout(out), redirect_stderr(err):
        got = cli.main([*args, *(["--json"] if as_json else [])])
    assert got == code, (got, out.getvalue(), err.getvalue())
    if not as_json:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def edit(page, *pairs):
    for old, new in pairs:
        assert old in page, old
        page = page.replace(old, new)
    return page


def ids(*args):
    return [row["id"] for row in call("list", *args, page=REGISTER)["results"]]


def check_register():
    data = call("list", page=REGISTER)
    first, second = data["results"]
    assert first["notice_type"] == "Proclamation to take land" and first["published"] == data["meta"]["latest_data"] == "2026-11-09"
    assert second["project"] == "Kumeū Secondary School Project - 60 Station Rd, Kumeū" and second["url"].endswith("/2026118")
    assert "superseded, withdrawn" in data["meta"]["caution"] and data["meta"]["listed"] == 2 and not data["meta"]["partial"]
    assert ids("kumeu") == ids("60 station road") == ids("--type", "intention") == ["2026118"]
    assert ids("SH22 drury") == ids("--type", "Proclamation to take land") == ["2026119"]
    assert ids("--district", "north auckland") == ["2026119", "2026118"]
    # Real empty answers: a word, a house number and a district with nothing listed.
    assert ids("wanaka") == ids("11 karaka") == ids("--district", "Otago") == []
    assert "0 of 2 notices" in call("list", "wanaka", page=REGISTER, as_json=False)
    assert "South Auckland" in call("list", "--district", "Auckland", page=REGISTER, code=2)["error"]["message"]
    assert "combined project" in call("list", "--type", "designation", page=REGISTER, code=2)["error"]["message"]

    # A row with one odd or missing value keeps its place, with that value null and named.
    data = call("list", page=edit(REGISTER, ("05 November 2026", "soon")))
    assert data["results"][1]["published"] is None and data["meta"]["partial"] and "Station Rd" in data["meta"]["warnings"][0]
    blank = re.sub(r'(notice-district">)North Auckland', r"\1", REGISTER, count=1)
    data = call("list", page=blank)
    assert data["results"][0]["district"] is None and "2026119: district missing" in data["meta"]["warnings"][0]
    assert [r["id"] for r in call("list", "--district", "North Auckland", page=blank)["results"]] == ["2026118"]
    assert "not stated" in call("list", page=blank, as_json=False)
    # A row with no link to its notice is left out and named. The other one is returned.
    data = call("list", page=edit(REGISTER, ('href="/our-work/crown-property-management/public-works-act-notices/2026118"', 'href="/other"')))
    assert len(data["results"]) == 1 and "Row 2" in data["meta"]["warnings"][0]
    # A longer register is read to its end. A later page that fails is said, and keeps the first.
    first = edit(REGISTER, ("</main>", '<nav class="pager"><a rel="next" href="?keyword_search=&amp;page=1">Next</a></nav></main>'))
    second = edit(REGISTER, ("2026119", "2026090"), ("State Highway 22 Drury", "Otaki"))
    data = call("list", page=[first, second])
    assert [r["id"] for r in data["results"]] == ["2026119", "2026118", "2026090"] and not data["meta"]["partial"]
    assert [r["id"] for r in call("list", "otaki", page=[first, second])["results"]] == ["2026090"]
    data = call("list", page=[first, cli.nzfetch.FetchError("timed out")])
    assert len(data["results"]) == 2 and data["meta"]["partial"] and "Page 2" in data["meta"]["warnings"][0]
    # LINZ shows the form and no table when nothing is listed.
    bare = re.sub(r"<table.*?</table>", "", REGISTER, flags=re.S)
    data = call("list", page=bare)
    assert data["results"] == [] and data["meta"]["listed"] == 0 and "no notices at all" in data["meta"]["warnings"][0]
    for page in ("", REGISTER[:5000], bare.replace('value="All" selected="selected"', 'value="All"').replace(
            '<option value="1569"', '<option selected="selected" value="1569"'), bare.replace("</form>", "</form><p>Unable to load notices.</p>"),
            edit(REGISTER, ('scope="col">District', 'scope="col">Region')),
            edit(REGISTER, ("public-works-act-notices/2026", "other/2026")),
            edit(REGISTER, ("</main>", '<nav class="pager"><a rel="next" href="/elsewhere">Next</a></nav></main>'))):
        call("list", page=page, code=6)


def check_notices():
    data = call("show", "2026119", page=TAKEN)
    row = data["results"][0]
    assert (row["published"], row["district"], row["process"], row["section"]) == ("2026-11-09", "North Auckland", "Standard PWA process", "S26")
    assert [s["heading"] for s in row["schedules"]] == ["First Schedule – Land", "Second Schedule – Lease Land"]
    assert row["schedules"][0]["rows"][0]["Area ha"] == "1.4460" and len(row["schedules"][0]["rows"]) == 2
    assert row["contact_paragraphs_left_out"] == 0 and "14th day after" in " ".join(row["text"]) and not data["meta"]["partial"]
    row = call("show", "2026118", page=INTENDED)["results"][0]
    assert row["notice_type"] == "Notice of intention to take land" and row["schedules"][0]["caption"] == "Land"
    assert row["contact_paragraphs_left_out"] == 1 and cli.MARKER in row["text"] and "example.invalid" not in json.dumps(row)
    assert any("20 working days" in line for line in row["text"])
    assert "3.5354" in call("show", "2026118", page=INTENDED, as_json=False)
    # An email address does not take the way to object, or its deadline, with it.
    row = call("show", "2026118", page=edit(INTENDED, ("within 20 working days", "or court@example.invalid, within 20 working days")))["results"][0]
    line = next(line for line in row["text"] if "20 working days" in line)
    assert cli.DETAIL_MARKER in line and "@" not in json.dumps(row) and row["contact_paragraphs_left_out"] == 2
    # A schedule without heading cells keeps its first parcel.
    bare = edit(TAKEN, ('<th scope="col">Area ha</th><th scope="col">Description</th>', "<td>0.5000</td><td>Part Lot 1</td>"))
    block = call("show", "2026119", page=bare)["results"][0]["schedules"][0]
    assert block["columns"] == ["Column 1", "Column 2"] and [r["Column 1"] for r in block["rows"]] == ["0.5000", "1.4460", "0.1127"]
    # Wording outside paragraphs, lists, headings and tables is flagged, not lost quietly.
    data = call("show", "2026119", page=edit(TAKEN, ("<p>GOD SAVE", "<div>This notice is withdrawn.</div><p>GOD SAVE")))
    assert data["meta"]["partial"] and "does not read" in data["meta"]["warnings"][0]
    # A schedule with uneven rows is flagged, never guessed.
    data = call("show", "2026119", page=edit(TAKEN, ("<td>0.0392</td>", "")))
    assert len(data["results"][0]["schedules"]) == 1 and data["meta"]["partial"] and "Second Schedule" in data["meta"]["warnings"][0]
    assert call("show", "2026119", page=edit(TAKEN, ("<span>S26</span>", "<span></span>")))["meta"]["partial"]
    missing = cli.nzfetch.UnexpectedReply("HTTP 404")
    missing.status = 404
    assert "no notice" in call("show", "2026999", page=missing, code=2)["error"]["message"]
    call("show", "drury", page=TAKEN, code=2)
    for page in (INTENDED, TAKEN[:4000], edit(TAKEN, ("2026-11-09T", "2099-11-09T")), edit(TAKEN, ('class="hide notice__body"', 'class="other"'))):
        call("show", "2026119", page=page, code=6)


def check_failures():
    call("list", page=cli.nzfetch.Blocked("challenge"), code=4)
    call("list", page=cli.nzfetch.WrongPage("x answered HTTP 202, which is not a finished reply"), code=4)
    call("list", page=cli.nzfetch.WrongPage("x was answered by a different page"), code=6)
    call("show", "2026119", page=cli.nzfetch.FetchError("timed out"), code=5)
    call("list", "", page=REGISTER, code=2)
    call("list", "--region", "Otago", page=REGISTER, code=2)


def check_fixtures():
    check_register()
    check_notices()
    check_failures()


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("register and notice fixtures")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report["ok"] else 1)
