#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import argparse
import json
from smoke_test import check_fixtures
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

from contract_test import audit_skill  # noqa: E402
from provenance import (  # noqa: E402
    add_spatial_arguments,
    error_envelope,
    geojson_envelope,
    parse_bbox,
    provenance,
    result_envelope,
)

def check_provenance_contract() -> None:
    check_fixtures()

    # Synthetic metadata tests do not claim a live source or a verified licence.
    meta = provenance("https://example.invalid/data", "Fixture publisher")
    assert "licence" not in meta and "latest_data" not in meta
    cached = provenance(
        "https://example.invalid/data", "Fixture publisher",
        licence="Fixture terms", latest_data="2026-09", retrieved_at="2026-10-01T01:02:03Z",
    )
    assert cached["licence"] == "Fixture terms" and cached["latest_data"] == "2026-09"
    assert cached["retrieved_at"] == "2026-10-01T01:02:03Z"
    normalised = provenance(
        "https://example.invalid/data", "Fixture publisher",
        retrieved_at="2026-10-01T14:02:03+13:00",
    )
    assert normalised["retrieved_at"] == cached["retrieved_at"]
    try:
        provenance("https://example.invalid/data", "Fixture publisher", retrieved_at="2026-10-01T01:02:03")
    except ValueError:
        pass
    else:
        raise AssertionError("naive retrieval timestamp accepted")
    assert result_envelope([], cached)["results"] == []
    failure = error_envelope(4, "rate-limited", meta, retry_after="60")
    assert failure["error"]["type"] == "blocked" and failure["error"]["retry_after"] == "60"

    assert parse_bbox("174,-37,175,-36") == (174.0, -37.0, 175.0, -36.0)
    invalid_boxes = (
        "174,-37,175", "a,b,c,d", "nan,-37,175,-36", "174,-37,inf,-36",
        "175,-37,174,-36", "174,-36,175,-37", "-181,-37,175,-36",
        "174,-91,175,-36", "174,-37,181,-36", "174,-37,175,91", "174,-37,174,-36",
    )
    for invalid in invalid_boxes:
        try:
            parse_bbox(invalid)
        except argparse.ArgumentTypeError:
            pass
        else:
            raise AssertionError(f"invalid bbox accepted: {invalid}")
    parser = argparse.ArgumentParser()
    add_spatial_arguments(parser)
    args = parser.parse_args(["--bbox", "174,-37,175,-36", "--format", "geojson"])
    assert args.bbox == (174.0, -37.0, 175.0, -36.0) and args.format == "geojson"
    assert parser.parse_args(["--bbox=-180,-90,180,90"]).bbox == (-180.0, -90.0, 180.0, 90.0)
    collection = geojson_envelope([], meta)
    assert collection == {"type": "FeatureCollection", "features": [], "meta": meta}


def main() -> int:
    import cli
    from smoke_test import offline
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/month.json").read_text())
    data = offline(sample[cli.ACTIVITY], sample[cli.PERFORMANCE], "--location", "Wéstón–Creek")
    assert len(data["results"]) == 7
    a, b = sample[cli.ACTIVITY], sample[cli.PERFORMANCE]
    assert offline(a, b, "--location", "Weston Creek WiC")["results"] == data["results"]
    assert offline(a, b, "--location", "Weston Creek Walk‑in Centre")["results"] == data["results"]
    from unittest.mock import patch
    dickson = [dict(a[0], location="Dickson")]
    for location in ("Inner North", "‘Īnner–North’ (Dickson)"):
        with patch.object(cli, "fetch", side_effect=[
                [{"count": "1", "max_updated_at": dickson[0][":updated_at"]}], dickson, [{"count": "0"}], []]), \
                patch.object(cli.time, "sleep"), patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.side_effect = lambda tz: datetime(2026, 12, 23, tzinfo=tz)
            assert cli.lookup(["--location", location])["results"][0]["location"] == "Dickson"
    conflict = offline(a, b + [dict(b[-1], monthly_outcome="99")])
    assert conflict["meta"]["skipped_count"] == 2 and len(conflict["results"]) == 13
    assert {s["row"] for s in conflict["meta"]["skipped"]} == {len(b), len(b) + 1}
    assert all(s["group"] == "Referred to ED" for s in conflict["meta"]["skipped"])
    broken = offline(a + [dict(a[0], time_period="Sep 2026", monthly_outcome="?")], b)
    assert broken["meta"]["report_month"] == "2026-08" and len(broken["results"]) == 14
    assert broken["meta"]["skipped_count"] == 1
    latest = dict(a[0], time_period="Sep 2026")
    conflicts = a + [latest, dict(latest, monthly_outcome="1")]
    previous = offline(conflicts, b)
    assert previous["meta"]["report_month"] == "2026-08" and len(previous["results"]) == 14
    assert previous["meta"]["sources"][cli.ACTIVITY]["latest_data"] == "2026-08"
    assert previous["meta"]["skipped_count"] == 2 and previous["meta"]["stale"]
    assert offline(conflicts, b, "--month", "2026-09")["error"]["code"] == 6
    # A verified row in the other table still establishes the newer month.
    mixed = offline(conflicts, b + [dict(b[0], time_period="Sep 2026")])
    assert mixed["meta"]["report_month"] == "2026-09" and len(mixed["results"]) == 1
    assert mixed["meta"]["sources"][cli.ACTIVITY]["latest_data"] == "2026-08"
    assert offline([latest, latest], [])["error"]["code"] == 6
    withheld = offline([latest, latest], b)
    assert withheld["meta"]["sources"][cli.ACTIVITY]["latest_data"] is None
    assert withheld["meta"]["partial"] and len(withheld["results"]) == len(b)
    assert offline(a + [None], b, "--month", "2026-09")["error"]["code"] == 6
    empty = offline(sample[cli.ACTIVITY][:0], sample[cli.PERFORMANCE][:0])
    assert empty["results"] == [] and "No activity" in empty["meta"]["note"]
    assert offline([], [], count=1)["error"]["code"] == 6
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        check_provenance_contract()
        result["checks"].extend(("provenance", "json_errors", "cached_metadata", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_empty():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch

    from smoke_test import offline

    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/month.json").read_text())
    replies = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        parts = iter(replies)
        with redirect_stdout(io.StringIO()) as out, patch.object(cli.time, "sleep"), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (
                    json.dumps(next(parts)).encode(), "application/json", url)):
            assert cli.main(flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No activity" in out.getvalue()
    for bad in ([{"count": "0", "error": "maintenance"}], [{"count": "0", "max_updated_at": None}], []):
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[bad, [], *replies[2:]]):
            assert cli.lookup([])["error"]["code"] == 6
    with patch.object(cli.time, "sleep"), patch.object(cli.nzfetch, "fetch_bytes", side_effect=lambda url, **kw: (
            b'[{"count":"0"}]', "application/json", url.split("?")[0])):
        assert cli.lookup([])["error"]["code"] == 6
    rows = sample[cli.ACTIVITY]
    count = {"count": str(len(rows)), "max_updated_at": rows[0][":updated_at"], "error": "maintenance"}
    with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=[[count], rows, *replies[2:]]):
        assert cli.lookup([])["error"]["code"] == 6
    for good, bad in ((cli.ACTIVITY, cli.PERFORMANCE), (cli.PERFORMANCE, cli.ACTIVITY)):
        rows = sample[good]
        ok = [[{"count": str(len(rows)), "max_updated_at": rows[0][":updated_at"]}], rows]
        for failure in ([cli.nzfetch.FetchError("timeout")], [[{"count": "1"}], []]):
            calls = ok + failure if good == cli.ACTIVITY else failure + ok
            with patch.object(cli.time, "sleep"), patch.object(cli, "fetch", side_effect=calls):
                data = cli.lookup([])
            assert len(data["results"]) == len(rows) and data["meta"]["partial"]
            assert not data["meta"]["paging_complete"] and data["meta"]["sources"][bad]["total"] is None
            assert "unavailable" in data["meta"]["note"] and "No " not in data["meta"]["note"]
    mixed = offline([], sample[cli.PERFORMANCE])
    assert mixed["results"] and "No activity listed" in mixed["meta"]["note"]


if __name__ == "__main__":
    check_empty()
    raise SystemExit(main())
