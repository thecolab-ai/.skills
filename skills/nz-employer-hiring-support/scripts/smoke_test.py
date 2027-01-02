#!/usr/bin/env python3
"""Offline checks on saved pages, then two live requests."""
from __future__ import annotations

from unittest.mock import patch

import cli
import runtime
from check_tools import FIXTURES, failures, invoke, live

DIRECTORY, BOOST, MAINSTREAM = ((FIXTURES / f"{name}.html").read_text(encoding="utf-8")
                                for name in ("directory", "apprenticeship-boost", "mainstream-programmes"))
PAGES = {"": DIRECTORY, "/apprenticeship-boost": BOOST, "/mainstream-programmes": MAINSTREAM}


def ask(pages: dict[str, str], *args, missing: Exception | None = None):
    """Answer from the saved pages. Any other programme page is ``missing``, or has nothing about money."""
    other = BOOST.replace("Payment rates", "Things to know").replace("$500", "money")

    def reply(url, **_options):
        page = pages.get(url.removeprefix(cli.URL))
        if page is None and missing:
            raise missing
        return (page or other).encode(), "text/html", url

    with patch.object(runtime.nzfetch, "fetch_bytes", side_effect=reply):
        return invoke(cli, *args)


def check_fixture() -> None:
    code, data = ask(PAGES, "programmes")
    assert code == 0 and [row["programme"] for row in data["results"]] == [
        "flexi-wage", "apprenticeship-boost", "mana-in-mahi", "skills-for-industry", "in-work-support",
        "mainstream-programmes", "modification-grant-for-your-business"]

    # The amount keeps its GST basis, its period and the notices beside it.
    code, data = ask(PAGES, "amounts", "--programme", "apprentice")
    row, = data["results"]
    assert data["meta"]["latest_data"] == row["page_updated"] == "2026-07-13"
    assert data["meta"]["source_url"].endswith("/apprenticeship-boost")
    said = {section["section"]: section["text"] for section in row["sections"]}
    assert said["Payment rates: How much you get"][0].startswith("You can get $500 a month, per eligible apprentice, not including GST.")
    assert "- Tuesday 5 January 2027 - Normal payment dates resume." in said["Payment rates: How it's paid"]

    # "Full wages" has no figure but is an amount all the same.
    row, = ask(PAGES, "amounts", "--programme", "mainstream")[1]["results"]
    text = "\n".join(line for section in row["sections"] for line in section["text"])
    assert "- an 80% wage subsidy for the first six months" in text and "pay the client's full wages" in text
    assert "  - specialised equipment" in text

    row, = ask(PAGES, "programme", "Apprenticeship Boost")[1]["results"]
    assert {"Who can't get it", "How to apply: Apply for your first payment"} <= {s["section"] for s in row["sections"]}
    assert not {"Related", "Share this content", "Employers"} & {s["section"] for s in row["sections"]}

    # Every programme: a page without an amount says so, a page that fails is named.
    code, data = ask(PAGES, "amounts")
    assert len(data["results"]) == 7 and not data["meta"]["partial"] and data["results"][0]["note"]
    gone = runtime.nzfetch.UnexpectedReply("HTTP 404")
    some = {**PAGES, "/flexi-wage": BOOST, "/skills-for-industry": BOOST}
    code, data = ask(some, "amounts", missing=gone)
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 4 and len(data["meta"]["skipped"]) == 3
    assert ask({"": DIRECTORY}, "amounts", missing=gone)[0] == 6

    for bad in (["programme", "kiwisaver"], ["programme", "in"], ["programme", ""], ["amounts", "--programme", " "], ["programme"]):
        assert ask(PAGES, *bad)[0] == 2, bad
    for page in (DIRECTORY.replace("/employers/subsidies-training-and-other-help/", "/new/"), DIRECTORY.replace("Updated on", "On"),
                 DIRECTORY.replace("</html>", ""), DIRECTORY.replace("h1", "h2")):
        assert ask({**PAGES, "": page}, "programmes")[0] == 6
    failures(cli, "programmes")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: programmes, amounts with their terms, partial answers and failures")

    def boost(data):
        row, = data["results"]
        assert row["page_updated"] >= "2026-07-13" and "$" in str(row["sections"])

    ok = live(cli, "programmes", ["programmes"], lambda data: [data["results"][4]])
    ok &= live(cli, "Apprenticeship Boost amounts", ["amounts", "--programme", "apprenticeship"], boost)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
