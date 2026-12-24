#!/usr/bin/env python3
"""Check fee types, date sources and one live price list."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
PAGE = (FIX / "hire.html").read_text(encoding="utf-8")
FAQ = (FIX / "faq.html").read_text()
DATES = (FIX / "pages.xml").read_text()
INDEX = f"<sitemapindex><sitemap><loc>{cli.BASE}/sitemap_pages_1.xml?from=1&amp;to=2</loc></sitemap></sitemapindex>"
NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def trimmed():
    return patch.object(cli, "GROUPS", {"BEDDING": 1, "CARSEATS": 1, cli.SERVICE: 1})


def fixture():
    with trimmed():
        cot, capsule, fitting = cli.prices(PAGE)
    assert cot["item"] == "Wooden Cot" and len(cot["rates"]) == 5
    assert capsule["rates"]["1 to 4 nights"] == "$70.00" and capsule["rates"]["3mths"] == "$150"
    assert fitting["rates"] == {"service": "$25 for up to 2"}
    assert cli.minimum(FAQ) == "$30" and cli.page_map(INDEX).endswith("from=1&to=2")
    assert cli.dates(DATES, NOW)[1].startswith("2025-")


if __name__ == "__main__":
    fixture()
    print("[PASS] fixture duration and service fees")
    data = cli.lookup(["capsule"])
    if "error" in data:
        error = data["error"]
        skipped = error["code"] in (4, 5)
        print("[SKIP]" if skipped else "[FAIL]", error["message"])
        raise SystemExit(0 if skipped else 1)
    assert any(len(row["rates"]) == 9 for row in data["results"])
    print("[PASS] live hire guide", data["meta"]["total"], "rows")
