#!/usr/bin/env python3
"""Test register completeness and local selection offline."""
import json
from pathlib import Path

import cli
from contract_test import audit_skill
from smoke_test import CATALOGUE, CSV, fixtures, invoke


def main():
    report = audit_skill(Path(__file__).resolve().parents[1])
    assert report["ok"], report
    fixtures()
    row, = invoke("--grant", "Lord Mayor’s Community Fund - Wynnum Manly",
                  "--recipient", "Alliance Francaise", csv=CSV.replace(b"Red Cross", "Alliance Française".encode()))["results"]
    assert row["organisation_recipient"] == "Alliance Française Wynnum"
    args = ["--round", "2024-25", "--recipient", "red cross"]
    assert invoke(*args)["results"][0]["amount_approved"] == "454.54"
    assert not invoke(*args, "--grant", "historical")["results"]
    assert invoke(*args, csv=CSV.replace(b"454.54", b""))["results"][0]["amount_approved"] is None
    assert invoke("--grant", "Historical Organisations")["meta"]["returned"] == 1
    partial = invoke(*args, csv=CSV.replace(b"Trauma Teddies toy-making supplies", b""))
    assert partial["results"][0]["project"] is None and partial["meta"]["partial"]
    assert "11992" in partial["meta"]["warnings"][-1]
    for broken in (CSV.replace(b"Councillor grants", b""), CSV.replace(b"2024-25,Red", b"2024-26,Red")):
        good = invoke("--round", "2024-25", csv=broken)
        assert good["meta"]["total"] == 2 and good["meta"]["skipped_count"] == 1
        assert good["results"][0]["index"] == "12030" and "11992" in good["meta"]["warnings"][-1]
        assert "11992" in invoke(*args, csv=broken, expected=6)["error"]["message"]
    for invalid in ([], ["--round", "2025-25"], ["--round", "2015-16"], ["--recipient", " "],
                    ["--grant", "arts", "--invalid"]):
        invoke(*invalid, expected=2)
    for broken in (b"", CSV[:120], CSV.replace(b"11992", b"12030"), CSV.replace(b"amount_", b"fee_"),
                   CSV.replace(b"2024-25", b"2024-26"), CSV.replace(b"454.54", b"454,54")):
        invoke(*args, csv=broken, expected=6)
    invoke(*args, catalogue={**CATALOGUE, "fields": []}, expected=6)
    invoke(*args, failure=cli.nzfetch.Blocked("403"), expected=4)
    invoke(*args, failure=cli.nzfetch.FetchError("timeout"), expected=5)
    limited = invoke(*args, failure=cli.nzfetch.RateLimited("429", retry_after="12"), expected=4)
    assert limited["error"]["retry_after"] == "12"
    print(json.dumps(report))


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    main()
