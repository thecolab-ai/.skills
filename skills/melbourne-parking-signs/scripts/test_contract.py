#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

import smoke_test

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


if __name__ == "__main__":
    from smoke_test import cli, patch, run
    sample = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
    info = [dict(dataset_id=k, metas={"default": dict(data_processed="2022-01-01T00:00:00+00:00",
                                                    records_count=len(sample[k]))}) for k in sample]
    pages = [dict(total_count=2, results=info), sample[cli.STREETS], sample[cli.SIGNS]]
    with patch.object(cli.nzfetch, "fetch_json", side_effect=pages):
        code, old = run("--zone", "7981")
        assert code == 0 and "over a year old" in old["meta"]["warning"]
    import cli
    assert cli.plain("Hawke’s  Bay – Türkiye") == cli.plain("Hawkes Bay-Turkiye") == "hawkes bay turkiye"
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        smoke_test.fixtures()
        result["checks"].append("parking_inventory_fixtures")
    print(json.dumps(result))
    sys.exit(0 if result["ok"] else 1)
