#!/usr/bin/env python3
"""Audit the skill and exercise ACT road crash summaries without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    from cli import plain
    assert plain("Hawke’s Bay 2026–27") == plain("Hawkes Bay 2026-27")
    assert plain("Türkiye") == plain("Turkiye") and not plain(" ’ ")
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "days old" in exercise_fixtures()["meta"]["warning"]
        result["checks"].append("crash_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_empty():
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    import cli
    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    view = dict(id=cli.ID, licenseId="CC_40_BY", attribution=cli.OWNER, rowsUpdatedAt=1797950345,
                description="within the ACT from 2015 to 2025 via AFP Crash Report Form",
                columns=[dict(fieldName=k) for k in rows[0]])
    (stats,), empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        args = ["2025"] + flags
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=[view, [stats], empty]), \
                redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    counts = dict(n=0, located=0, typed=0)
    with (patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=[view, [counts], empty]),
          redirect_stdout(io.StringIO()) as out):
        assert cli.main(["2025", "--json"]) == 0, out.getvalue()
    for wrong in [dict(stats, n=False), dict(stats, next=2), *(dict(stats, **{field: "1"}) for field in stats)]:
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=[view, [wrong], empty]), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["2025", "--json"]) == 6


def check_redirects():
    from unittest import TestCase
    from unittest.mock import patch
    import cli

    url = f"https://{cli.HOST}/resource/{cli.ID}.json?%24where=1%3D0&%24order=crash_id"
    path, query = url.split("?")
    canonical = path + "/?" + "&".join(reversed(query.split("&"))).replace("%24", "$")
    invalid = (path, url + "&page=2", path + "/other?" + query)
    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        fetch.return_value = (b"[]", "application/json", canonical)
        assert cli.fetch_json(url, 700_000) == []
        for final in invalid:
            fetch.return_value = (b"[]", "application/json", final)
            with TestCase().assertRaisesRegex(ValueError, "Redirect"):
                cli.fetch_json(url, 700_000)


def check_crash_answers():
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    import cli

    rows = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    view = dict(id=cli.ID, licenseId="CC_40_BY", attribution=cli.OWNER, rowsUpdatedAt=1797950345,
                description="within the ACT from 2015 to 2025 via AFP Crash Report Form",
                columns=[dict(fieldName=k) for k in rows[0]])

    def run(data, *flags, code=0, stats=None, human=False):
        if stats is None:
            stats = dict(n=len(data), located=sum("suburb_location" in r for r in data), typed=len(data))
        argv = ["2025", *flags] + ([] if human else ["--json"])
        with (patch.object(cli.time, "sleep"),
              patch.object(cli, "fetch_json", side_effect=[view, [stats], data]) as fetch,
              redirect_stdout(StringIO()) as out):
            assert cli.main(argv) == code, out.getvalue()
        if human:
            return out.getvalue()
        result = json.loads(out.getvalue())
        assert result.get("error", {}).get("code", 0) == code
        if not code:
            for field in ("road_condition", "weather_condition", "lighting_condition", "intersection", "midblock"):
                assert field in fetch.call_args.args[0]
        return result

    rural = [dict(rows[0], suburb_location="RURAL - MAJURA"),
             dict(rows[1], suburb_location="MAJURA (RURAL)", crash_severity="Injury"),
             dict(rows[2], suburb_location="MAJURA")]
    for name in ("Rural—Majura", "Mājura (Rural)", "majura rural"):
        answer, = run(rural, "--suburb", name)["results"]
        assert answer["crashes"] == 2
        assert answer["suburb_labels"] == {"RURAL - MAJURA": 1, "MAJURA (RURAL)": 1}
        assert answer["by_road_condition"] == {"Good dry surface": 1, "Wet surface": 1}
        assert answer["by_weather_condition"] == {"Fine": 1, "Light rain": 1}
        assert answer["by_lighting_condition"] == {"Daylight": 1, "Semi-darkness": 1}
        assert answer["by_intersection"] == answer["by_midblock"] == {"YES": 1, "NO": 1}
        assert answer["by_type"][1]["by_severity"] == {"Injury": 1}
    assert run(rural, "--suburb", "Majura")["results"][0]["crashes"] == 1
    for label, severity in (("Mājura (Rural)", "Injury"), ("RURAL - MAJURA", "Property damage only")):
        exact, = run(rural, "--suburb", label, "--exact-label")["results"]
        assert exact["crashes"] == 1 and exact["by_severity"] == {severity: 1}
        assert len(exact["by_type"]) == len(exact["suburb_labels"]) == 1
    run(rural, "--exact-label", code=2)
    run(rural, "--suburb", "Majura rural", "--exact-label", code=2)
    typo = [dict(rows[0], suburb_location="JERRABOMBERRA (RURL)"), *rows[1:]]
    assert run(typo, "--suburb", "Jerrabomberra rural")["results"][0]["crashes"] == 1
    answer, = run([dict(rows[0], midblock=None), *rows[1:]])["results"]
    assert answer["by_midblock"]["Not recorded"] == 1
    assert answer["by_type"][0]["by_severity"] == {"Property damage only": 2}

    stats = dict(n=3, located=2, typed=3)
    for odd, label in ((None, "row 1"), ({}, "row 1"), ({"crash_id": "broken"}, "broken"),
                       (dict(rows[0], crash_severity="new"), "327250"),
                       (dict(rows[0], crash_date="invalid"), "327250"),
                       (dict(rows[0], road_condition=[]), "327250")):
        result = run([odd, *rows[1:]], stats=stats)
        meta = result["meta"]
        assert meta["skipped"] == 1 and meta["skipped_ids"] == [label]
        assert label in meta["warning"] and meta["year_records"] == 3 and meta["year_missing_suburb"] == 1
        assert result["results"][0]["crashes"] == 2
    repeated = run([rows[0], rows[0], rows[2]])
    assert repeated["meta"]["skipped_ids"] == ["327250", "327250"]
    assert repeated["results"][0]["crashes"] == 1
    mixed = [*rural[:2], dict(rural[2], crash_date="bad")]
    run(mixed, "--suburb", "Majura", code=6)
    message = run(mixed, "--suburb", "Rural Majura", human=True)
    assert all(t in message for t in ("Skipped 1", "329080", "RURAL - MAJURA", "Wet surface", "Injury"))
    run(rows, stats=dict(stats, typed=2), code=6)
    run(rows, stats=dict(stats, located=3), code=6)
    run([{k: v for k, v in rows[0].items() if k != "crash_id"}, *rows[1:]],
        stats=dict(stats, located=3), code=6)
    run([dict(row, crash_severity="bad") for row in rows], code=6)
    run([dict(rows[0], crash_date="2024-01-01T00:00:00.000"), *rows[1:]], code=6)
    run([dict(rows[0], crash_id=None, crash_date="2024-01-01T00:00:00.000"), *rows[1:]], code=6)

    import smoke_test
    with (patch.object(smoke_test, "exercise_fixtures"), patch.object(cli, "lookup", return_value=run(rows)),
          redirect_stdout(StringIO()) as log):
        smoke_test.main()
    assert "[PASS] fixture" in log.getvalue() and "[PASS] live" in log.getvalue()


if __name__ == "__main__":
    check_crash_answers()
    check_redirects()
    check_empty()
    raise SystemExit(main())
