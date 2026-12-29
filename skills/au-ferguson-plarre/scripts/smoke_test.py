#!/usr/bin/env python3
"""Check listing semantics before a bounded live category read."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/listing.html").read_text(encoding="utf-8")


def sample(*args, page=PAGE):
    with patch.object(cli, "fetch", side_effect=[page]):
        return cli.lookup(["cakes", *args])


def fixtures():
    data = sample()
    assert data["meta"]["total"] == 4 and not data["meta"]["partial"]
    pack, cake, voucher, photo = data["results"]
    assert pack["name"] == "Berry & Cream Pack" and pack["price"] == "$16.00"
    assert pack["minimum"] == "min. 3" and pack["servings"] == "4" and pack["crossed_out"] == "$19.00"
    assert cake["labels"] == ["Currently unavailable"] and cake["servings"] is None
    assert voucher["price"] is None and voucher["labels"] == ["In store only"]
    assert photo["price"] == "from $90.00" and photo["servings"] == "20 / 40"
    assert sample("--find", "bERRY")["results"] == [pack]


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture prices, qualifiers, minimum, servings and labels")
    data = cli.lookup(["cakes"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        m = data["meta"]
        assert m["paging_complete"] and m["returned"] + m["skipped_count"] == m["total"]
        assert any(r["price"] and r["url"].startswith(cli.BASE + "/") for r in data["results"])
        print("[PASS] live cakes", m["returned"], "skipped", m["skipped"])
