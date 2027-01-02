#!/usr/bin/env python3
"""Offline checks on a saved sample of the feed, then two live requests."""
from __future__ import annotations

import copy
import json
from unittest.mock import patch

import cli
import runtime
from check_tools import FIXTURES, failures, invoke, live

SAMPLE = json.loads((FIXTURES / "services.json").read_text(encoding="utf-8"))


def ask(feed, *args):
    body = feed if isinstance(feed, bytes) else json.dumps(feed).encode()
    with patch.object(runtime.nzfetch, "fetch_bytes", return_value=(body, "application/json", cli.URL)):
        return invoke(cli, *args)


def check_fixture() -> None:
    # A part of a region's name is enough, and the description tells the two services apart.
    code, data = ask(SAMPLE, "services", "--region", "whanganui")
    assert code == 0 and [r["id"] for r in data["results"]] == [100, 34] and not data["meta"]["partial"]
    assert data["results"][0]["phone"] == "0800 40 50 11"
    code, data = ask(SAMPLE, "services", "--region", "Manawatu Whanganui", "--mentions", "home-visits")
    assert [r["id"] for r in data["results"]] == [100]
    assert data["meta"]["not_mentioned"] == ["Te Ohu Auahi Mutunga (TOAM) (Manawat\u016b-Whanganui)"]

    code, data = ask(SAMPLE, "services", "--search", "blenheim")
    assert [r["name"] for r in data["results"]] == ["Te Piki Oranga"] and data["results"][0]["branches"] == ["Nelson", "Blenheim"]
    row, = ask(SAMPLE, "services", "--region", "Gisborne")[1]["results"]
    assert row["phone"] == "(06) 869 0457" and "face-to-face" in row["mentions"]
    row, = ask(SAMPLE, "services", "--region", "Te Tai Poutini")[1]["results"]
    assert {"text", "video", "group", "nrt", "mobile"} <= set(row["mentions"]) and "home-visits" not in row["mentions"]

    # No match is an empty answer. An unknown region or an empty value is an error.
    code, data = ask(SAMPLE, "services", "--search", "zzzz")
    assert code == 0 and data["results"] == [] and "No listing matched" in data["meta"]["notes"][1]
    assert ask(SAMPLE, "services", "--region", "Palmerston North")[0] == 2
    for bad in (["--region", ""], ["--mentions", "vapes"], ["--search", " "]):
        assert ask(SAMPLE, "services", *bad)[0] == 2
    assert {"region": "Wellington", "region_maori": "Te Whanga-nui-a-Tara", "services": 1} in ask(SAMPLE, "regions")[1]["results"]

    # One odd listing is set aside and named. A feed that is mostly odd, empty or another shape is refused.
    odd = copy.deepcopy(SAMPLE)
    odd["items"][0]["branches"] = None
    code, data = ask(odd, "services", "--region", "Whanganui")
    assert code == 0 and data["meta"]["partial"] and len(data["results"]) == 1
    assert data["meta"]["skipped"][0]["record"].endswith("Whanganui Stop Smoking Service")
    unnamed = copy.deepcopy(SAMPLE)
    unnamed["regions"][SAMPLE["items"][0]["term"]]["lbl"] = None
    code, data = ask(unnamed, "services", "--region", "Gisborne")
    assert code == 0 and len(data["results"]) == 1 and len(data["meta"]["skipped"]) == 2
    for item in odd["items"]:
        item["title"] = None
    for feed in (odd, {"regions": SAMPLE["regions"], "items": []}, {"items": SAMPLE["items"]}, [], {"error": "down"}):
        assert ask(feed, "services")[0] == 6
    assert ask(b'{"regions": {', "services")[0] == 6
    failures(cli, "services")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: regions, mentions, branches, odd records and failures")

    def region(data):
        assert data["results"] and all(row["phone"] and row["description"] for row in data["results"])

    ok = live(cli, "Whanganui services", ["services", "--region", "Whanganui"], region)
    ok &= live(cli, "regions", ["regions"], lambda data: [1 / row["services"] for row in data["results"]])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
