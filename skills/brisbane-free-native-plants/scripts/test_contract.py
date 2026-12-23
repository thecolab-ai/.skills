#!/usr/bin/env python3
"""Check filters and partial results against five published species entries."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    rows = sample["rows"]
    info = dict(sample["info"], records_count=len(rows))
    dataset = dict(dataset_id="free-native-plants-species", metas={"default": info})

    def run(*args, expected=0, source=rows):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[dataset, source]):
            result = cli.lookup(list(args))
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result.get("error", {}).get("code", 0) == expected, result
        if expected:
            assert not result["results"]
        return result

    full = run()
    m = full["meta"]
    assert m["returned"] == m["total"] == len(rows) and m["paging_complete"] and not m["partial"]
    assert m["latest_data"] == info["modified"]
    both = run("--species", "  GreVILLea ")["results"]
    assert [r["index"] for r in both] == [13, 20]
    assert "two metres" in both[0][cli.DESCRIPTION] and "5 metres" in both[1][cli.DESCRIPTION]
    violet, = run("--type", "groundcovers", "--attracts", "frogs")["results"]
    assert violet["species"] == "Native Violet (Viola banksii)" and "15 centimetres" in violet[cli.DESCRIPTION]
    assert run("--species", "Xanthostemon")["results"][0]["species"].endswith("- seasonal")
    assert "floral emblem" in run("--species", "fimbriata")["results"][0]["species"]
    for args in (["--type", " "], ["--species", "unlisted"], ["--attracts", "fish"],
                 ["--species", "violet", "--type", "trees"]):
        run(*args, expected=2)
    for bad in ([], rows[:-1], rows + rows, [rows[0]] * len(rows), {"results": rows, "next": "page2"}):
        run(expected=6, source=bad)
    for duplicate in (rows[0], dict(rows[3], index=4)):
        altered = rows[:3] + [duplicate, rows[4]]
        data = run(source=altered)
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 2 and meta["total"] == 5
        assert [(g["row"], g["index"], g["species"]) for g in meta["skipped"]] == [
            (1, 4, rows[0]["species"]), (4, 4, duplicate["species"])]
        assert data["results"] == both + full["results"][-1:]
        assert run("--species", "wattle", source=altered)["meta"]["returned"] == 1
        run("--species", "violet", expected=6, source=altered)
    for change in (dict(index=None), dict(type=""), dict(attracts=None), {cli.DESCRIPTION: 0}):
        altered = [dict(rows[0], **change)] + rows[1:]
        meta = run(source=altered)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 4
        assert meta["skipped"][0]["species"] == rows[0]["species"]
        run("--species", "violet", expected=6, source=altered)
    run(expected=6, source=[{"plant": "unknown"}] * len(rows))
    run(expected=4, source=cli.nzfetch.Blocked("403"))
    run(expected=5, source=cli.nzfetch.FetchError("timeout"))
    limit = run(expected=4, source=cli.nzfetch.RateLimited("HTTP 429", retry_after="90"))
    assert limit["error"]["retry_after"] == "90"
    info["modified"] = "2001-01-01T00:00:00Z"
    assert "over one year old" in run()["meta"]["scope"]
    info["modified"] = "2099-12-01T00:00:00Z"
    run(expected=6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
