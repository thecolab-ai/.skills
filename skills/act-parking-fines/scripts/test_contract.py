#!/usr/bin/env python3
"""Audit the skill and exercise ACT parking summaries without network access."""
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
        result["checks"].append("parking_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_empty():
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    import cli
    dates = dict(smallest="2021-07-01T00:00:00.000", largest="2026-12-19T00:00:00.000")
    view = dict(id=cli.ID, licenseId="CC_40_BY", attribution="Access Canberra", rowsUpdatedAt=1797948654,
                columns=[dict(fieldName="date", cachedContents=dates)])
    (stats,), empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    for flags in (["--json"], []):
        args = ["2026-11"] + flags
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=[view, [stats], empty]), \
                redirect_stdout(io.StringIO()) as out:
            status = cli.main(args)
        assert status == 0, out.getvalue()
        assert "none listed" in out.getvalue().lower(), out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]
    for summary in (dict(stats, tickets="0"), dict(stats, tickets=None), dict(n=0, amounts=0, tickets=0)):
        with (patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=[view, [summary], empty]),
              redirect_stdout(io.StringIO()) as out):
            assert cli.main(["2026-11", "--json"]) == 0, out.getvalue()
    for wrong in [dict(stats, n=False), dict(stats, next=2), dict(stats, tickets="1"),
                   *(dict(stats, **{field: "1"}) for field in stats)]:
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=[view, [wrong], empty]), \
                redirect_stdout(io.StringIO()):
            assert cli.main(["2026-11", "--json"]) == 6


def check_notice_types_and_skips():
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    import cli

    sample = Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json"
    rows = json.loads(sample.read_text())
    dates = dict(smallest="2021-07-01T00:00:00.000", largest="2026-12-19T00:00:00.000")
    view = dict(id=cli.ID, licenseId="CC_40_BY", attribution="Access Canberra", rowsUpdatedAt=1797948654,
                columns=[dict(fieldName="date", cachedContents=dates)])
    stats = dict(n="5", amounts="4", tickets="5")

    def run(*args, first=rows[0], summary=stats, code=0, human=False):
        data = [view, [summary], [first, *rows[1:]]]
        with patch.object(cli.time, "sleep"), patch.object(cli, "fetch_json", side_effect=data), \
                redirect_stdout(io.StringIO()) as out:
            assert cli.main(["2026-11", *args, *([] if human else ["--json"])]) == code, out.getvalue()
        return out.getvalue() if human else json.loads(out.getvalue())

    assert run("--type", "pin_lpr")["meta"]["infringements"] == 1
    mao = run("--location", "Kingston", "--type", "PIN_MAO")
    assert mao["meta"]["notice_type"] == "PIN_MAO" and mao["meta"]["penalty_aud"] == 145
    assert run("--type", "PIN")["meta"]["rows_missing_amount"] == 1
    assert "PIN_LPR" in run("--type", "PIN_LPR", human=True)
    run("--type", "other", code=2)
    for bad in (None, {}, dict(rows[0], date="bad"), dict(rows[0], inf_type="unknown"),
                dict(rows[0], offence_location=[]), dict(rows[0], offence_desc=""),
                dict(rows[0], infringement_count="?"), dict(rows[0], sum_of_penalty_amount="oops")):
        meta = run(first=bad)["meta"]
        assert meta["partial"] and meta["skipped_count"] == 1 and meta["skipped"][0]["row"] == 1
        assert meta["infringements"] == 4 and meta["month_unlocated_infringements"] is None
        assert "partial" in meta["warning"].lower()
    bad = dict(rows[0], inf_type="other")
    assert run(first=bad)["meta"]["skipped"][0]["offence"] == rows[0]["offence_desc"]
    assert "GARRAN" in run(first=bad, human=True)
    assert run("--offence", "missing", first=bad, code=6)["meta"]["skipped_count"] == 1
    run(first=bad, summary=dict(stats, tickets="7"), code=6)
    run(first=dict(rows[0], infringement_count="?"), summary=dict(stats, tickets="4"), code=6)
    run(first=dict(rows[0], date="2026-10-31T00:00:00.000"), code=6)
    run(first=dict(rows[0], nextPage=2), code=6)
    # A bad value must not hide a second copy of a daily key.
    run(first=dict(rows[1], sum_of_penalty_amount="?"), code=6)
    run(first=dict(rows[1], infringement_count="?"), code=6)
    run(first=dict(rows[0], error="unavailable"), code=6)


def check_redirects():
    from unittest import TestCase
    from unittest.mock import patch
    import cli

    url = f"https://{cli.HOST}/resource/{cli.ID}.json?%24where=1%3D0&%24order=%3Aid"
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


if __name__ == "__main__":
    check_redirects()
    check_empty()
    check_notice_types_and_skips()
    raise SystemExit(main())
