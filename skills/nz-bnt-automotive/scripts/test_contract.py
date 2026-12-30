#!/usr/bin/env python3
"""Exercise locator failures and local filtering without network access."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, check_fixture


def run(code, *args, source=SAMPLE, final=cli.URL):
    output = StringIO()
    reply = source if isinstance(source, Exception) else (json.dumps(source).encode(), "application/json", final)
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]), redirect_stdout(output):
        assert cli.main(list(args)) == code
    result = json.loads(output.getvalue())
    assert result["meta"]["source_url"] == cli.URL
    assert result["meta"]["retrieved_at"].endswith("Z") and "latest_data" not in result["meta"]
    if code:
        assert result["results"] == [] and result["error"]["code"] == code
    return result


def check_cli():
    check_fixture()
    feature = SAMPLE["features"][0]
    props = dict(feature["properties"], name="BNT Wanganui", Path="/bnt-wanganui")
    props["description"] = props["description"].replace("Example", "Hawkes&#039;s Bay").replace("0123", "123")
    other = dict(feature, properties=props)
    pair = dict(SAMPLE, features=[feature, other])
    for term in ("Whanganui", "Hawke’s Bāy", "BNT–Whanganui"):
        row, = run(0, "--find", term, "--json", source=pair)["results"]
        assert row["name"] == "BNT Wanganui" and "Hawkes's Bay 123" in row["address"]
        assert row["url"] == cli.BASE + "/bnt-wanganui"
    assert len(run(0, "--find", "0123", "--json", source=pair)["results"]) == 2
    street = props["description"].replace("Hawkes&#039;s Bay", "Wanganui Manawatu-Wanganui")
    branch = dict(other, properties=dict(props, description=street))
    run(2, "--find", "01", "--json", source=dict(SAMPLE, features=[branch]))
    for term in ("Lane Whanganui", "Manawatū–Whanganui", "Whanganui 0123", "0123 New Zealand"):
        row, = run(0, "--find", term, "--json", source=dict(SAMPLE, features=[branch]))["results"]
        assert row["address"].endswith("Wanganui Manawatu-Wanganui 123 New Zealand")
    alternate = props["description"].replace("Hawkes&#039;s", "Hawke&#039;s")
    branch = dict(feature, properties=dict(feature["properties"], description=alternate))
    for term in ("Hawke’s Bay", "Hawkes's Bay", "Hawke’s Bay 0123"):
        data = run(0, "--find", term, "--json", source=dict(SAMPLE, features=[branch, other]))
        assert len(data["results"]) == 2
    assert run(0, "--json", source=SAMPLE)["results"][0]["url"] is None
    unsafe = dict(other, properties=dict(props, Path="//outside.example"))
    assert run(0, "--json", source=dict(SAMPLE, features=[unsafe]))["results"][0]["url"] is None
    for bad in (dict(other, geometry=None), dict(other, properties=dict(props, open_hours=None)), None):
        mixed = dict(SAMPLE, features=[feature, bad])
        data = run(0, "--format=geojson", source=mixed)
        meta = data["meta"]
        assert len(data["features"]) == 1 and meta["partial"] and meta["skipped_count"] == 1
        assert meta["skipped"][0]["position"] == 2 and meta["total"] == 2
        if bad:
            assert meta["skipped"][0]["name"] == props["name"]
        run(6, "--find", "Whanganui", "--json", source=mixed)
        run(6, "--bbox", "0,0,1,1", "--json", source=mixed)
    duplicate = run(0, "--json", source=dict(SAMPLE, features=[feature, other, other]))
    assert duplicate["meta"]["skipped_count"] == 2 and len(duplicate["results"]) == 1
    reply = (json.dumps(dict(SAMPLE, features=[None, other])).encode(), "application/json", cli.URL)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(StringIO()) as output:
        assert cli.main([]) == 0
    assert "Skipped 1" in output.getvalue() and cli.BASE + "/bnt-wanganui" in output.getvalue()
    assert run(0, "--find", "mapua", "--json")["meta"]["returned"] == 1
    geo = run(0, "--find", "Sample Lane", "--bbox", "174.7,-36.7,175,-36", "--format", "geojson")
    assert geo["features"][0]["geometry"] == SAMPLE["features"][0]["geometry"]
    assert run(0, "--bbox", "0,0,1,1", "--json")["results"] == []
    run(2, "--find", "unknown", "--json")
    run(2, "--find", " ", "--json")
    for box in ("nan,0,2,1", "175,-36,174,-35", "1,2,3"):
        run(2, "--bbox", box, "--format=geojson")
    for source in (None, {}, dict(SAMPLE, features=None), dict(SAMPLE, next="page2"),
                   dict(SAMPLE, features=SAMPLE["features"] * 2)):
        run(6, "--json", source=source)
    for key in ("open_hours", "description", "gsl_props_phone_rendered"):
        changed = deepcopy(SAMPLE)
        del changed["features"][0]["properties"][key]
        run(6, "--json", source=changed)
    bad = deepcopy(SAMPLE)
    bad["features"][0]["geometry"]["coordinates"].reverse()
    run(6, "--json", source=bad)
    run(4, "--json", source=cli.nzfetch.Blocked("403"))
    run(5, "--json", source=cli.nzfetch.FetchError("timeout"))
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
    assert run(4, "--json", source=limited)["error"]["retry_after"] == "60"


assert cli.plain("Hawke’s Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27")
assert not cli.plain(" ’ ")


def check_empty():
    import io

    empty = (Path(__file__).parents[1] / "tests/fixtures/empty.json").read_bytes()
    run(6, "--json", source=json.loads(empty), final=cli.BASE)
    run(0, "--json", final=cli.URL + "/")
    for flags in ([], ["--json"]):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(empty, "application/json", cli.URL)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--find", "Nelson", *flags]) == 0, out.getvalue()
        assert "None listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


if __name__ == "__main__":
    check_empty()
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        check_cli()
        report["checks"].extend(["address and hours", "spatial search", "error handling"])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
