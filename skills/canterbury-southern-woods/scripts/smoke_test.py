#!/usr/bin/env python3
"""Check Southern Woods product and search formats."""
from pathlib import Path
import cli

DIR = Path(__file__).resolve().parents[1] / "tests/fixtures"
PAGE = (DIR / "plant.html").read_text(encoding="utf-8")
SEARCH = (DIR / "search.html").read_text(encoding="utf-8")
URL = cli.BASE + "/shop/apple-braeburn/"


def fixtures():
    rows, meta = cli.plant(PAGE, URL)
    assert len(rows) == 2 and not meta["skipped"] and "Braeburn" in meta["plant"]
    assert rows[0]["each_nzd"] == "75.00" and "February 2027" in rows[0]["availability"]
    assert rows[0]["backorders_allowed"] and rows[0]["stock_label"] is None
    assert rows[0]["bulk"] == [dict(condition="10 or more", each_nzd="67.50")]
    assert rows[1]["each_nzd"] == "100.00" and rows[1]["stock_label"] == "42 in stock"
    assert rows[1]["grade"] == "250-300cm" and "MM106" in rows[1]["pot_size"]
    results, info = cli.catalogue(SEARCH, "apple", 1)
    assert results[0]["product_url"] == URL and info["total"] == 3 and info["pages"] == 2


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture plant and search")
    for args in (["search", "apple"], ["plant", "cordyline-australis"]):
        data = cli.lookup(args)
        if "error" in data:
            if data["error"]["code"] in (4, 5):
                print("[SKIP]", data["error"]["message"])
                break
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
        assert data["results"] and not data["meta"]["partial"]
        print("[PASS] live", *args, data["meta"]["returned"])
