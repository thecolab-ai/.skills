#!/usr/bin/env python3
"""Fixture checks, then the newest documents live."""
from checks import smoke
from test_contract import offline

if __name__ == "__main__":
    raise SystemExit(smoke(
        offline,
        (("agenda",), lambda d: d["meta"]["order_paper_no"].isdigit() and d["results"][0]["order"].startswith("1")),
        (("upcoming",), lambda d: len(" ".join(d["results"][0]["statement"])) > 60),
        (("progress",), lambda d: any(s["entries"] for s in d["results"])),
        (("sittings", "--page", "2"), lambda d: len(d["results"]) == 10),
    ))
