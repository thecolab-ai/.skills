#!/usr/bin/env python3
"""Check the saved tables, then the emergency and Civil Defence tables live."""
from contextlib import redirect_stdout
from datetime import date
import io
import json
from unittest.mock import patch

import cli
import schedules
from offline import ask, saved

FILES = dict(zip(cli.TABLES, ("emergency", "income", "assets", "stand-down", "re-establishment", "benefit-transfer", "rural", "civil-defence")))
PAGES = {cli.FOLDER + cli.TABLES[key][0]: saved(name + ".html") for key, name in FILES.items()}
PAGES[cli.FOLDER + "at-5-december-2022-emergency-and-essential-needs.html"] = saved("emergency-2022.html")


def rows(result):
    return [r for g in result["groups"] for r in g["rows"]]


def fixture():
    with patch.object(schedules, "today", lambda: date(2026, 12, 30)):
        emergency, = ask(cli, PAGES, "get", "emergency")["results"]
    food = [r for r in rows(emergency) if r["category"] == "Food"]
    assert [r["amounts"][0]["nzd"] for r in food] == [200.0, 300.0, 450.0, 550.0]
    assert {r["amounts"][0]["period"] for r in food} == {"in a 26-week period"} and {r["status"] for r in food} == {"non-recoverable"}
    dental, = [r for r in rows(emergency) if "dental" in r["category"]]
    assert dental["amounts"][0]["published"] == "$1000 per immediate family member"
    assert dental["amounts"][0]["period"] == "in a 52-week period"


def live(*argv):
    out = io.StringIO()
    with redirect_stdout(out):
        cli.main([*argv, "--json"])
    return json.loads(out.getvalue())


def main():
    fixture()
    print("[PASS] fixture emergency table")
    for argv, words in ((("get", "emergency", "--match", "food"), "Food"), (("get", "civil-defence", "--match", "single"), "Single")):
        data = live(*argv)
        if "error" in data:
            outage = data["error"]["code"] in (4, 5)
            print("[SKIP]" if outage else "[FAIL] live", data["error"]["message"])
            return 0 if outage else 1
        assert not data["meta"]["partial"] and all("$" in a["published"] for r in rows(data["results"][0]) for a in r["amounts"])
        print("[PASS] live", words, len(rows(data["results"][0])), "rows from", data["results"][0]["effective_from"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
