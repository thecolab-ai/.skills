#!/usr/bin/env python3
"""Offline checks: the real page, odd records, failures and the repository contract."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1] / "lib"))
from contract_test import audit_skill  # noqa: E402

PAGE = (ROOT / "tests/fixtures/camping.html").read_text(encoding="utf-8")


def call(*args, code=0, page=PAGE, as_json=True):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]), redirect_stdout(out), redirect_stderr(err):
        got = cli.main([*args, *(["--json"] if as_json else [])])
    assert got == code, (got, out.getvalue(), err.getvalue())
    if not as_json:
        return out.getvalue() + err.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and "status" not in data
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def edit(*pairs):
    page = PAGE
    for old, new in pairs:
        assert old in page, old
        page = page.replace(old, new)
    return page


def check_fixtures():
    data = call()
    sites, meta = data["results"], data["meta"]
    assert [(s["name"], s["maximum_stay"][:8], s["toilets"], s["tents"]) for s in sites] == [
        ("Bendigo", "3 nights", True, True), ("Lowburn", "3 nights", True, False), ("Jacksons Inlet", "1 night ", False, False),
        ("Champagne Gully", "1 night ", True, True), ("Pines Camp", "3 nights", True, False)]
    assert all(s["maximum_stay"].endswith("in each calendar month") and s["self_contained_vehicles"] for s in sites)
    assert all(s["notice_url"].startswith("https://www.linz.govt.nz/") for s in sites)
    assert sites[4]["district"] == "Mackenzie District" and sites[2]["latitude"] == -45.08712488305023
    assert meta["latest_data"] == "2026-11-17" and not meta["partial"] and not meta["warnings"] and meta["listed"] == 5
    assert "Fires are not permitted." in meta["rules"] and "first come" in meta["introduction"]
    assert [s["name"] for s in call("PUKAKI")["results"]] == [s["name"] for s in call("pines")["results"]] == ["Pines Camp"]
    assert [s["name"] for s in call("--tents", "--toilets")["results"]] == ["Bendigo", "Champagne Gully"]
    # Nothing meets the filter: a real, empty answer.
    data = call("lowburn", "--tents")
    assert data["results"] == [] and data["meta"]["total"] == 0
    assert "No camping area on the page has" in call("lowburn", "--tents", as_json=False)
    assert "3 nights in each calendar month" in call("bendigo", as_json=False)
    assert "Pines Camp" in call("lake dunstan", code=2)["error"]["message"]

    # A site with no limit keeps its place, with the limit null.
    broken = edit(("<li>Maximum stay: 1 night in each calendar month</li><li>This camping area", "<li>This camping area"))
    data = call(page=broken)
    assert len(data["results"]) == 5 and data["meta"]["partial"] and "Jacksons Inlet" in data["meta"]["warnings"][0]
    assert call("jacksons inlet", page=broken)["results"][0]["maximum_stay"] is None
    # A site whose list is gone is named and left out. Asking for it is not "no such site".
    head, _, rest = PAGE.partition("<li>Location: State Highway 8, Cromwell Gorge 9383</li>")
    gone = head + rest.partition("<h3>Champagne")[0].replace("<li>", "<li>x ") + "</ul><h3>Champagne" + rest.partition("<h3>Champagne")[2]
    data = call(page=gone.replace("x Coordinates", "Position").replace("x Maximum stay", "Limit"))
    assert data["results"][2]["name"] == "Champagne Gully" and "Jacksons Inlet" in data["meta"]["warnings"][0]
    assert "Jacksons Inlet but its details" in call("jacksons", code=6, page=gone)["error"]["message"]
    # A closure typed beside a site or above them all is passed on, in text too.
    shut = edit(("<ul><li>Location: State Highway 8, Bendigo", "<p>Closed until 1 March.</p><ul><li>Location: State Highway 8, Bendigo"),
                ("<h2>Central Otago District", "<p>High lake levels.</p><h2>Central Otago District"),
                ("Tents are permitted</li></ul><h3>Lowburn", "Tents are permitted</li><li>Toilets shut in July</li></ul><h3>Lowburn"))
    data = call("bendigo", page=shut)
    assert "Closed until 1 March." in data["results"][0]["published"] and data["meta"]["introduction"].endswith("High lake levels.")
    assert data["results"][0]["toilets"] is None
    shut = call("bendigo", page=shut, as_json=False)
    assert "Closed until 1 March." in shut and "Toilets shut in July" in shut and "High lake levels." in shut
    assert "Also on the page" not in call(as_json=False)
    # Silence is null, not "no".
    data = call("lowburn", page=edit(("<li>Tents are not permitted</li></ul><h3>Jacksons", "</ul><h3>Jacksons")))
    assert data["results"][0]["tents"] is None and data["meta"]["partial"]
    # Two different limits for one site are reported.
    data = call(page=edit(("<strong>Bendigo</strong>: 3 nights", "<strong>Bendigo</strong>: 2 nights")))
    assert "gives two limits" in data["meta"]["warnings"][0]
    assert call(page=edit(("We manage 5", "We manage 6")))["meta"]["partial"]

    call("", code=2)
    call("--dogs", code=2)
    call(code=4, page=cli.nzfetch.Blocked("challenge"))
    call(code=4, page=cli.nzfetch.WrongPage("x answered HTTP 202, which is not a finished reply"))
    call(code=6, page=cli.nzfetch.WrongPage("x was answered by a different page"))
    assert call(code=5, page=cli.nzfetch.FetchError("timed out"))["error"]["type"] == "upstream_unavailable"
    for page in ("", PAGE[:6000], edit(("Maximum stay:", "Stay"), ("Location:", "At"), ("Coordinates:", "Position")), edit(("2026-11-17T", "2099-11-17T")), edit(("<time ", "<span ")),
                 edit(("Camping areas in Central", "Offices in Central"))):
        call(code=6, page=page)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    if report["ok"]:
        check_fixtures()
        report["checks"].append("camping area fixtures")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report["ok"] else 1)
