#!/usr/bin/env python3
"""Check Brisbane weed traits, aliases, names and incomplete data."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def check_fixtures():
    rows = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text(encoding="utf-8"))
    info = dict(records_count=len(rows), publisher=cli.PUBLISHER, license="CC BY 4.0",
                attributions=["© Brisbane City Council 2022"], modified="2020-01-02T18:00:00+00:00")
    custom = {"last-updated-custom": "2020-01-03"}
    dataset = dict(dataset_id="brisbane-weeds", metas=dict(default=info, custom=custom))

    def run(*args, expected=0, source=rows):
        with patch.object(cli.nzfetch, "fetch_json", side_effect=[dataset, source]):
            data = cli.lookup([*args, "--json"])
        assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"] == cli.SOURCE_URL
        assert data.get("error", {}).get("code", 0) == expected, data
        if expected:
            assert not data["results"]
        return data

    data = run()
    sample = [{**rows[0], cli.FIELDS["aliases"]: "Devil&#039;s rope, Koster’s curse, Nopal Cardón"}] + rows[1:]
    for query in ("Devil's rope", "Koster's curse", "Nopal Cardon"):
        assert run("--name", query, source=sample)["results"][0]["aliases"].startswith("Devil's rope")
    meta = data["meta"]
    assert meta["returned"] == meta["total"] == 6 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"] == "2020-01-03" and "over two days" in meta["warning"]
    assert data["results"][-1]["flower"] is None and data["results"][-1]["flowering_time"] is None
    pears = run("--name", "PRICKLY  pear")["results"]
    assert len(pears) == 2 and "other than" in pears[0]["botanical_name"]
    assert run("--name", "Orange tuna")["results"] == pears[1:]
    assert run("--name", "OPUNTIA ELATA")["results"] == pears[1:]
    assert run("--foliage", "grey", "--leaf-form", "cladode")["results"] == pears[:1]
    aquatic, = run("--flower", "Purple", "--type", "aquatic", "--leaf-form", "simple")["results"]
    assert aquatic["botanical_name"] == "Eichhornia crassipes"
    lantana, = run("--arrangement", "opposite", "--flower", "pink")["results"]
    assert lantana["flowering_time"] == "Year round" and lantana["common_name"] == "Lantana"
    for args in (["--name", "  "], ["--flower", "pur"], ["--type", "unlisted"],
                 ["--type", "tree", "--flower", "white"], ["--unknown"]):
        run(*args, expected=2)
    for bad in ([], rows[:-1], dict(next="page"), [None] * 6):
        run(expected=6, source=bad)
    for bad in (None, {}, dict(rows[0], flowercolour=42), dict(rows[0], payload_fields_type="other")):
        altered = [bad] + rows[1:]
        meta = run(source=altered)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["returned"] == 5
        assert meta["skipped"][0]["row"] == 1
        run("--foliage", "grey", source=altered, expected=6)
    repeated = run(source=rows[:-1] + rows[:1])
    assert repeated["results"] == data["results"][1:-1] and repeated["meta"]["skipped_count"] == 2
    run(expected=4, source=cli.nzfetch.Blocked("403"))
    run(expected=5, source=cli.nzfetch.FetchError("timeout"))
    assert run(expected=4, source=cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"
    now = cli.datetime(2026, 12, 31, 23, 59, 45, tzinfo=cli.AEST)
    with patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        clock.now.return_value = now
        custom["last-updated-custom"] = "2027-01-01"
        for seconds, expected in ((45, 0), (600, 6)):
            info["modified"] = (now + cli.timedelta(seconds=seconds)).astimezone(cli.timezone.utc).isoformat()
            run(expected=expected)
    custom["last-updated-custom"] = "2099-01-01"
    run(expected=6)


if __name__ == "__main__":
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
