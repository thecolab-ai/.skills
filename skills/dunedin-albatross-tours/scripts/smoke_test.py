#!/usr/bin/env python3
"""Check listing and detail rows on trimmed pages and the live site."""
from pathlib import Path
import cli


def page(name):
    path = Path(__file__).resolve().parents[1] / "tests/fixtures" / (name + ".html")
    return path.read_text(encoding="utf-8") + "</html>"


TOURS = page("tours")
CLASSIC = page("albatross-classic")
PRIVATE = page("private-royal-tour")


def fixtures():
    tours, skipped = cli.catalogue(TOURS)
    assert not skipped and len(tours) == 2 and tours[0]["duration"] == "1 hour"
    rows, skipped = cli.fares(CLASSIC, tours[0])
    assert not skipped and rows[0]["price_nzd"] == "71.55" and rows[1]["conditions"] == "2A + 1C (Ages 5-17)"
    assert rows[-1]["price_nzd"] is None and "ticket" in rows[-1]["conditions"]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixtures")
    for args in ([], ["albatross-classic"]):
        data = cli.lookup(args)
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP]", data["error"]["message"])
                raise SystemExit(0)
            raise SystemExit(data["error"]["message"])
        assert len(data["results"]) == data["meta"]["total"] > 0 and not data["meta"]["partial"]
        print("[PASS]", data["meta"]["source_url"], data["meta"]["total"])
