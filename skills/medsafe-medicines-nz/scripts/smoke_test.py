#!/usr/bin/env python3
"""Parser fixtures plus bounded live probes. Access and network failures are skips."""
import json
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL / "scripts"))
from medsafe_products import parse_leaflets, parse_product_detail, parse_products  # noqa: E402


def live(label: str, *args: str) -> dict | None:
    done = subprocess.run([sys.executable, str(SKILL / "scripts" / "cli.py"), *args, "--json"], capture_output=True, text=True, timeout=60)
    payload = json.loads(done.stdout)
    if done.returncode in {4, 5}:
        print(f"[SKIP] network {label}: {payload['error']['message']}")
        return None
    assert done.returncode == 0, payload
    return payload


def main() -> int:
    fixtures = SKILL / "tests" / "fixtures"
    assert len(parse_products((fixtures / "product-search.html").read_text(encoding="utf-8"))) == 5
    total, leaflets = parse_leaflets((fixtures / "leaflet-search.html").read_text(encoding="utf-8"))
    assert total == len(leaflets) == 4
    assert parse_product_detail((fixtures / "product-detail.html").read_text(encoding="utf-8"), "7502")["trade_name"] == "Zyprexa"
    print("[PASS] fixture Medsafe product, leaflet and detail parsing")
    if payload := live("product search", "search", "olanzapine"):
        assert any(row["trade_name"] == "Zypine" and row["status"] for row in payload["results"])
        print("[PASS] live Medsafe product search")
    if payload := live("leaflet search", "leaflets", "zypine", "--type", "cmi"):
        assert payload["results"] and all(row["url"].endswith(".pdf") for row in payload["results"])
        print("[PASS] live Medsafe consumer leaflet links")
    if payload := live("product detail", "product", "7502"):
        assert payload["results"][0]["status"]
        print("[PASS] live Medsafe product detail")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
