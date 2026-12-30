#!/usr/bin/env python3
"""Offline checks with a shortened NSW fee list."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "tests/fixtures/fees.html").read_text(encoding="utf-8")


def invoke(code, *args, text=HTML, failure=None, redirect=""):
    response = (text.encode(), "text/html", cli.URL + redirect)
    out = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=response, side_effect=failure), \
            redirect_stdout(out):
        assert cli.main(["--json", *args]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] == cli.URL
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def check_fixture():
    blank = HTML.split("</h3>")[0] + "</h3></accordion-panel>" + HTML.split("</accordion-panel>")[1]
    invoke(6, text=blank)
    invoke(6, text=blank.replace("at 4 of", "at 0 of"))
    invoke(0, redirect="/")
    invoke(6, redirect="/archive")
    data = invoke(0)
    assert data["meta"]["total"] == 4 and data["meta"]["latest_data"] is None
    blue, kos, harbour, victoria = data["results"]
    assert blue["fee_lines"] == ["$8 per day, charged only in the Glenbrook area"]
    assert "$29" in kos["fee_lines"][0] and "$17" in kos["fee_lines"][0]
    assert "Yarrangobilly" in kos["fee_lines"][1]
    assert len(harbour["fee_lines"]) == 4 and "$20 per day" in harbour["fee_lines"][-1]
    assert "under review" in victoria["fee_lines"][0]
    assert invoke(0, "--park", "KOSCI")["results"] == [kos]


    assert invoke(0, "--park", "Glēnbrook")["results"] == [blue]
    area = invoke(0, "--park", "Chowder–Bay")
    assert area["results"] == [harbour] and "Matched fee text" in area["meta"]["notice"]
    assert invoke(0, "--park", "Bradley’s Head")["results"] == [harbour]
    assert invoke(0, "--park", "under review")["results"] == [victoria]
    basis = "This fee relates to motor vehicles, including motorbikes."
    intro = HTML.replace("<html>", f"<html><p>{basis}</p>")
    assert invoke(0, text=intro)["meta"]["entry_basis"] == basis
    assert "Vehicle-specific" in data["meta"]["notice"]
    assert "entry_basis" not in data["meta"]

    for broken, lost in [(HTML.replace("3 areas", "4 areas"), harbour),
                         (HTML.replace("$8 per day,", "unknown"), blue),
                         (HTML.replace("under review", "unknown"), victoria)]:
        partial = invoke(0, text=broken)
        assert partial["meta"]["partial"] and "Skipped 1" in partial["meta"]["notice"]
        assert lost["park"] in partial["meta"]["notice"]
        assert partial["results"] == [r for r in data["results"] if r != lost]
        invoke(6, "--park", lost["park"], text=broken)
    duplicate = HTML.replace("kosciuszko-national-park", "blue-mountains-national-park")
    reduced = invoke(0, text=duplicate)
    assert reduced["results"] == [harbour, victoria] and "Skipped 2" in reduced["meta"]["notice"]
    assert invoke(0, text=HTML.replace("</li>", ""))["results"] == [blue, victoria]
    invoke(6, text=HTML.replace("<p>", "<div>"))
    invoke(6, "--park", "missing", text=HTML.replace("<html>", "<html>Service unavailable"))
    invoke(6, text="<!--" + HTML + "-->")


def check_damaged_duplicate():
    broken = HTML.replace("$8 per day,", "unknown")
    for page in (broken.replace("Blue Mountains National Park", "Kosciuszko National Park"),
                 broken.replace("blue-mountains-national-park", "kosciuszko-national-park")):
        data = invoke(0, text=page)
        assert data["meta"]["total"] == 2 and "Skipped 2" in data["meta"]["notice"]
        invoke(6, "--park", "Kosciuszko", text=page)


def check_page_links():
    invoke(6, text=HTML.replace("</html>", '<a href="?page=2">Next</a></html>'))
    invoke(0, text=HTML.replace("</html>", '<a href="/news?page=2">News</a></html>'))


def errors():
    invoke(6, text=HTML.replace("</html>", '<link rel = "alternate NEXT" href="?start=10"></html>'))
    invoke(0, text=HTML.replace("</html>", '<link rel="next-door" href="?start=10"></html>'))
    invoke(2, "--park", "unknown")
    invoke(2, "--park", "")
    invoke(2, "--page", "2")
    for broken in ("", HTML[:-30], HTML + HTML, HTML.replace("at 4 of", "at 5 of"),
                   HTML.replace("<hr />", "", 1), HTML + '<a rel="next">Next</a>'):
        invoke(6, text=broken)
    invoke(4, failure=cli.nzfetch.Blocked("blocked"))
    invoke(5, failure=cli.nzfetch.FetchError("timeout"))
    limited = invoke(4, failure=cli.nzfetch.RateLimited("HTTP 429", retry_after="60"))
    assert limited["error"]["retry_after"] == "60"


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay - Cafe")
    assert cli.plain("  ’ ") == ""
    report = audit_skill(ROOT)
    check_fixture()
    check_damaged_duplicate()
    check_page_links()
    errors()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
