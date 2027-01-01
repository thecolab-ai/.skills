#!/usr/bin/env python3
"""Offline repository and NZDG calendar contracts."""
import json
import sys
from pathlib import Path

from smoke_test import fixtures

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_empty_listing():
    import cli
    import io
    from contextlib import redirect_stdout
    from unittest.mock import patch
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())

    def invoke(source, options, final=cli.API):
        output = io.StringIO()
        reply = json.dumps(source).encode(), "application/json", final
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), redirect_stdout(output):
            code = cli.main(options)
        return code, output.getvalue()

    from datetime import date
    with patch.object(cli, "datetime") as clock:
        clock.now.return_value.date.return_value = date(2027, 2, 22)
        code, raw = invoke(sample, ["--json"], cli.API + "/")
        assert code == 0 and json.loads(raw)["results"] == [] and "No approved events listed" in raw
        assert "No approved events listed" in invoke(sample, [])[1]
        assert invoke(sample, ["--json"], cli.CALENDAR)[0] == 6
        # A pending record without dates must not hide a verified approved event.
        pending = dict(sample["events"][0], id="pending", nzdgApproved=False, status="pending", end_date=None)
        mixed = {"events": [pending, *sample["events"]]}
        code, raw = invoke(mixed, ["--on", "2027-01-30", "--json"])
        assert code == 0 and len(json.loads(raw)["results"]) == 1
        assert invoke({"events": [pending]}, ["--json"])[0] == 6
        empty = {"events": []}
        code, raw = invoke(empty, ["--json"])
        assert code == 0 and json.loads(raw)["results"] == [] and "Coverage unknown" in raw
        assert "No approved events listed" in invoke(empty, [])[1]
        for bad in (dict(empty, next=2), {"events": [{"nzdgApproved": False}]}, dict(sample, next=2),
                    {"events": [dict(sample["events"][0], nzdgApproved=False)]}):
            assert invoke(bad, ["--json"])[0] == 6
        assert invoke(sample, ["--on", "2099-12-01", "--json"])[0] == 2
        clock.now.return_value.date.return_value = date(2027, 1, 21)
        first, second = sample["events"]
        draft = dict(pending, id=first["id"])
        for records in ([first, draft], [draft, first]):
            code, raw = invoke({"events": records}, ["--search", "Aucklānd", "--json"])
            assert code == 0 and json.loads(raw)["results"][0]["name"] == first["tournament_name"]
        odd = {"events": [dict(first, divisions=["Pro-Am"])]}
        code, raw = invoke(odd, ["--tour", "--json"])
        assert code == 0 and json.loads(raw)["results"][0]["divisions"] is None
        assert "divisions" in json.loads(raw)["meta"]["warning"]
        assert invoke(odd, ["--search", "Pro-Am", "--json"])[0] == 6
        assert invoke(odd, ["--on", "2027-01-01", "--search", "Pro-Am", "--json"])[0] == 2
        odd["events"].append(second)
        assert invoke(odd, ["--on", "2027-02-20", "--search", "Pro-Am", "--json"])[0] == 2
        major = dict(first, major=True, divisions="Pro-Am")
        calendar = {"events": [major, second]}
        for term in ("Major", "Pro–Am", "singles"):
            code, raw = invoke(calendar, ["--search", term, "--json"])
            assert code == 0
            row, = json.loads(raw)["results"]
            assert row["name"] == first["tournament_name"] and row["divisions"] == "Pro-Am"
        assert "Pro-Am" in invoke(calendar, [])[1]
        assert json.loads(invoke(calendar, ["--json"])[1])["results"][1]["divisions"] is None
        bad = dict(second, end_date="invalid")
        for items in ([bad, first], [first, bad], [first, bad, bad]):
            mixed = {"events": items}
            code, raw = invoke(mixed, ["--json"])
            meta = json.loads(raw)["meta"]
            assert code == 0 and meta["listed"] == meta["returned"] == 1
            assert f"Skipped {len(items)-1}" in meta["warning"] and second["tournament_name"] in meta["warning"]
            assert invoke(mixed, ["--search", "Roxburgh", "--json"])[0] == 6


if __name__ == "__main__":
    check_empty_listing()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    report = audit_skill(Path(__file__).resolve().parents[1])
    fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
