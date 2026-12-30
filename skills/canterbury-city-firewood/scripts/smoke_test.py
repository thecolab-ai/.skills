#!/usr/bin/env python3
"""Check both drying groups and delivery conditions on trimmed HTML."""
from datetime import datetime, timezone
from pathlib import Path
import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests" / "fixtures" / "prices.html").read_text(encoding="utf-8")
INDEX = """<sitemapindex><sitemap>
<loc>https://www.cityfirewood.co.nz/sitemap_pages_1.xml?from=1&amp;to=2</loc>
</sitemap></sitemapindex>"""
PAGES = """<urlset><url><loc>https://www.cityfirewood.co.nz/pages/price-list</loc>
<lastmod>2026-10-01T14:19:42+13:00</lastmod></url></urlset>"""
NOW = datetime(2026, 12, 24, tzinfo=timezone.utc)


def check():
    rows, skipped = cli.parse(PAGE)
    assert len(rows) == 6 and not skipped
    assert rows[0]["prices"]["6m³ load"] == "$1,020" and rows[0]["prices"]["Per m³"] == "$170"
    assert rows[2]["group"] == "Burn later" and rows[2]["name"] == "Dry It Yourself Oregon"
    assert rows[-2]["charge_per_load"] == "$50 to $55"
    assert rows[-1]["charge_per_load"] == "By distance, shown at checkout"


if __name__ == "__main__":
    check()
    print("PASS wood price bands, maturities and per-load charges")
