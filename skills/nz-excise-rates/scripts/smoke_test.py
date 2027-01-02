#!/usr/bin/env python3
"""Fixtures first, then the newest live alcohol and tobacco rates and one settled year."""
from fake_site import live
from test_contract import check_fixtures


def main() -> int:
    check_fixtures()
    print("[PASS] fixture notices, tables, units, years and failures")
    for kind, least in (("alcohol", 5), ("tobacco", 5)):
        data = live(kind)
        if data is None:
            continue
        assert len(data["results"]) >= least and not data["meta"]["partial"], data["meta"]
        assert all(rate["amount"] and rate["per"] for row in data["results"] for rate in row["rates"])
        print(f"[PASS] live {kind} rates start {data['meta']['rates_start']}: {len(data['results'])} lines")
    old = live("alcohol-levy", "--year", "2025")
    if old is not None:
        assert old["results"][0]["rates"][-1]["printed"] == "0.7890 cents per litre"
        print("[PASS] live 2025 alcohol levy from the archive")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
