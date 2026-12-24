#!/usr/bin/env python3
"""Check council item details, glossary matching and complete export handling."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    dataset, items = sample["meta"], sample["items"]
    dataset["dataset_id"] = "what-goes-in-my-bin"
    info = dataset["metas"]["default"]
    info["records_count"] = str(len(items))
    dataset["fields"] = [dict(dataset["fields"][0], name=k) for k in cli.OPTION_KEYS]

    def run(*args, expected=0, source=items):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[dataset, source]):
            result = cli.lookup(list(args))
        assert result["meta"]["retrieved_at"].endswith("Z")
        assert result.get("error", {}).get("code", 0) == expected, result
        if expected:
            assert not result["results"]
        return result

    full = run()
    assert full["meta"]["total"] == 4 and full["meta"]["paging_complete"]
    assert not full["meta"]["partial"] and full["meta"]["skipped_count"] == 0
    assert full["results"][0]["published_note"] is None
    assert full["results"][0]["options"][0]["label"] == "Yellow bin"
    batteries = run("--item", "  BaTTeRies ")
    assert batteries["meta"]["returned"] == 2 and batteries["meta"]["latest_data"] == info["modified"]
    first, second = batteries["results"]
    assert "e-scooter" in second["item_name"] and first["published_note"] != second["published_note"]
    assert "NOT accepted" in first["published_note"] and first["published_note_url"].startswith("https://")
    assert "4.5 tonnes" in first["options"][0]["description"]
    assert first["options"][1]["label"] == "Public drop off points"
    run("--item", "unknown", expected=2)
    run("--item", " ", expected=2)
    for bad in ([], items[:-1], items[1:] + items[-1:], {"error": "failed"}):
        run(expected=6, source=bad)
    for change in ({"option_4": "Other"}, {"option_1": "Unlisted"}, {"published_note": None},
                   {"item_name": ""}, {"published_note_url": "file:///test"}):
        altered = items[:-1] + [dict(items[-1], **change)]
        data = run("--item", "Aluminium cans", source=altered)
        assert data["results"] == full["results"][1:2]
        meta = data["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["total"] == 4
        assert meta["skipped"][0]["index"] == "21" and meta["skipped"][0]["row"] == 4
        assert meta["skipped"][0]["item_name"] == (altered[-1]["item_name"] or None)
        assert run("--item", "batteries", source=altered)["results"] == [first]
        run("--item", "e-scooter", source=altered, expected=6)
    for bad in (None, {}, dict(items[-1], index=None)):
        data = run(source=items[:-1] + [bad])
        assert data["meta"]["skipped"][0]["index"] is None and data["meta"]["returned"] == 3
    run(expected=6, source=[None] * 4)
    run(expected=6, source=items[:-1] + [dict(items[-1], index="20", published_note=None)])
    run(expected=4, source=cli.nzfetch.Blocked("403"))
    run(expected=5, source=cli.nzfetch.FetchError("timeout"))
    limit = run(expected=4, source=cli.nzfetch.RateLimited("HTTP 429", retry_after="90"))
    assert limit["error"]["retry_after"] == "90"
    info["modified"] = "2099-12-01T00:00:00Z"
    run(expected=6)


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
