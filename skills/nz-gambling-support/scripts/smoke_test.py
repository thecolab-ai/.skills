#!/usr/bin/env python3
"""Offline checks on a saved sample of the feed, then two live requests."""
from __future__ import annotations

import copy
import json
from unittest.mock import patch

import cli
from check_tools import FIXTURES, failures, invoke, live

SAMPLE = json.loads((FIXTURES / "services.json").read_text(encoding="utf-8"))


def ask(feed, *args):
    body = feed if isinstance(feed, bytes) else json.dumps(feed).encode()
    with patch.object(cli.fetch.__globals__["nzfetch"], "fetch_bytes", return_value=(body, "application/json", cli.URL)):
        return invoke(cli, *args)


def check_fixture() -> None:
    code, data = ask(SAMPLE, "services", "--region", "auckland")
    assert code == 0 and [r["id"] for r in data["results"]] == [235, 236, 239, 246] and not data["meta"]["partial"]
    asian = data["results"][0]
    assert {"label": "Phone", "text": "0800 862 342"} in asian["contacts"] and "video" in asian["mentions"]
    assert asian["availability"][0]["text"].endswith("Monday - Friday, 9am - 8pm.")

    # What a listing says, not what its contact numbers imply.
    code, data = ask(SAMPLE, "services", "--region", "Tamaki Makaurau", "--mentions", "phone")
    assert [r["name"] for r in data["results"]] == ["Asian Family Services", "PGF Services", "Gambling Helpline"]
    assert data["meta"]["not_mentioned"] == ["Mapu Maia (Auckland)"]
    assert "chat" in ask(SAMPLE, "services", "--search", "pgf kingsland")[1]["results"][0]["mentions"]

    # The same service has two text numbers at the source: say so, do not choose.
    code, data = ask(SAMPLE, "services", "--region", "West Coast", "--search", "mapu maia")
    assert any("3002 (Canterbury / Te Tai Poutini West Coast); 3022 (Auckland)" in n for n in data["meta"]["notes"])

    # Outlook's wrapper comes off, and links that are not web addresses are dropped.
    row, = ask(SAMPLE, "services", "--region", "Taranaki")[1]["results"]
    website, = [c for c in row["contacts"] if c["label"] == "Website"]
    assert website["links"][0].endswith("//tuiora.co.nz/") and len(website["links"]) == 1
    row, = ask(SAMPLE, "services", "--search", "Te Puke")[1]["results"]
    email, = [c for c in row["contacts"] if c["label"] == "Email"]
    assert "@" in email["text"] and "links" not in email and cli.web_link("5819") is None

    # No match is an empty answer. An unknown region or an empty value is an error.
    code, data = ask(SAMPLE, "services", "--search", "zzzz")
    assert code == 0 and data["results"] == [] and "No listing matched" in data["meta"]["notes"][1]
    assert ask(SAMPLE, "services", "--region", "Christchurch")[0] == 2
    for bad in (["--region", ""], ["--mentions", "fax"], ["--search", " "], ["--regio", "Auckland"]):
        assert ask(SAMPLE, "services", *bad)[0] == 2
    code, data = ask(SAMPLE, "regions")
    assert {"region": "Auckland", "region_maori": "T\u0101maki Makaurau", "services": 4} in data["results"]

    # One odd listing is set aside and named. A feed that is mostly odd, empty or another shape is refused.
    odd = copy.deepcopy(SAMPLE)
    odd["items"][0]["term"] = "999"
    code, data = ask(odd, "services", "--region", "Auckland")
    assert code == 0 and data["meta"]["partial"] and data["meta"]["skipped"][0]["record"] == "Asian Family Services"
    assert len(data["results"]) == 3
    unnamed = copy.deepcopy(SAMPLE)
    unnamed["regions"][next(i["term"] for i in SAMPLE["items"] if i["title"] == "Tui Ora")].pop("lbl")
    code, data = ask(unnamed, "services", "--region", "Auckland")
    assert code == 0 and len(data["results"]) == 4 and "Tui Ora" in [s["record"] for s in data["meta"]["skipped"]]
    for item in odd["items"]:
        item["features"] = None
    for feed in (odd, {"regions": SAMPLE["regions"], "items": []}, {"items": SAMPLE["items"]}, [], {"error": "down"}):
        assert ask(feed, "services")[0] == 6
    assert ask(b'{"regions": {', "services")[0] == 6
    assert ask(b"<html><title>Just a moment...</title></html>", "services")[0] in (4, 6)
    failures(cli, "services")


def main() -> int:
    check_fixture()
    print("[PASS] fixture: regions, mentions, differing numbers, odd records and failures")

    def region(data):
        names = [row["name"] for row in data["results"]]
        assert "Gambling Helpline" in names and all(row["contacts"] for row in data["results"])

    ok = live(cli, "Auckland services", ["services", "--region", "Auckland"], region)
    ok &= live(cli, "regions", ["regions"], lambda data: [1 / row["services"] for row in data["results"]])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
