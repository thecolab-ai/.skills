#!/usr/bin/env python3
"""Deterministic repository contract test for this skill."""
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "lib"))

import cli
from contract_test import audit_skill  # noqa: E402
from fixture_checks import check_fixtures  # noqa: E402


def main() -> int:
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in check_fixtures()["meta"]["caveat"]
        result["checks"].extend(("provenance", "json_errors", "terminal_inspections", "spatial_contract"))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


def check_empty():
    import io
    from contextlib import redirect_stdout

    files = Path(__file__).resolve().parents[1] / "tests/fixtures"
    info, _ = json.loads((files / "council.json").read_text())
    info["metas"]["default"]["records_count"] = 0
    data = json.loads((files / "empty.json").read_text())
    page = (files / "services.html").read_text()
    with TestCase().assertRaises(ValueError):
        cli.service_notes("<!--" + page + "-->")
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli, "fetch_json", side_effect=[info, data]), \
                patch.object(cli, "fetch_text", return_value=page):
            assert cli.main(["search", "307147"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "listed" in out.getvalue()
    for final, access, code in ((cli.RECORDS.replace("?", "/?"), cli.ACCESS + "/", 0),
                                (cli.RECORDS.split("?")[0], cli.ACCESS, 6), (cli.RECORDS, cli.ACCESS + "/other", 6)):
        replies = [(json.dumps(info).encode(), "", cli.SOURCE), (json.dumps(data).encode(), "", final),
                   (page.encode(), "", access)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(io.StringIO()):
            assert cli.main(["search", "307147", "--json"]) == code
    for bad in (dict(data, next="page2"), dict(data, error="unavailable")):
        with patch.object(cli, "fetch_json", side_effect=[info, bad]), \
                patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()):
            assert cli.main(["search", "307147", "--json"]) == 6


def check_terminal_search():
    import io
    from contextlib import redirect_stdout

    files = Path(__file__).resolve().parents[1] / "tests/fixtures"
    info, data = json.loads((files / "council.json").read_text())
    page = (files / "services.html").read_text()

    def lookup(query, *flags, expected=0):
        with patch.object(cli, "fetch_json", side_effect=[info, data]), \
                patch.object(cli, "fetch_text", return_value=page), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["search", query, *flags]) == expected, out.getvalue()
        return out.getvalue()

    rows = data["results"]
    rows[0].update(dda_compliant="Yes", tgsi_present="Yes", emergency_call_point="No",
                   accessibility="Disabled Access", gangway_width=3.7, gangway_length=20.4)
    quay, = json.loads(lookup("Queen’s Wharf Rd.", "--json"))["results"]
    assert quay["stop_id"] == "317593" and quay["gangway_width"] == 3.7 and quay["gangway_length"] == 20.4
    assert quay["dda_compliant"] == quay["tgsi_present"] == "Yes"
    assert quay["accessibility"] == "Disabled Access" and quay["emergency_call_point"] == "No"
    assert json.loads(lookup("‘317593’", "--json"))["results"] == [quay]
    assert "unspecified units" in lookup("317593")
    apollo, = json.loads(lookup("Apōllo Rd. ferry terminal", "--json"))["results"]
    assert apollo["stop_id"] == "307147"
    rows[1].update(suburb="St Lucia", description="UQ St Lucia ferry terminal")
    assert json.loads(lookup("UQ St. Lucia", "--json"))["meta"]["matched"] == 1
    lookup("UQ Street Lucia", "--json", expected=2)
    assert json.loads(lookup("UQ St", "--json"))["meta"]["matched"] == 1
    assert json.loads(lookup("St. Lūcia", "--json"))["meta"]["matched"] == 1
    rows[1]["last_inspection_date"] = None
    rows[2] = None
    rows[3]["gangway_width"] = -1
    result = json.loads(lookup("North–Quay", "--format=geojson"))
    assert result["features"][0]["properties"] == quay
    m = result["meta"]
    assert m["source_rows"] == 4 and m["partial"] and not m["complete"] and m["skipped_count"] == 3
    assert [s["stop_id"] for s in m["skipped"]] == ["317574", None, "307147"]
    lookup("Dockside", "--json", expected=6)
    text = lookup("317593")
    assert "Skipped 3" in text and "317574" in text and "3.7" in text
    rows[1] = rows[3] = dict(rows[0], hastus="317574",
                            url_terminal_query="https://jp.translink.com.au/plan-your-journey/stops/317574")
    assert json.loads(lookup("ferry", "--json"))["meta"]["skipped_count"] == 3
    lookup("317574", "--json", expected=6)


def check_catalogue_flags():
    url = cli.SOURCE
    for flags in ({"links": {"next": "page2"}}, {"links": [{"rel": "next", "href": "page2"}]},
                  {"data_visible": "false"}):
        body = json.dumps(dict(flags, metas={"default": {"records_count": 0}})).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", url)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    check_catalogue_flags()
    check_terminal_search()
    check_empty()
    from cli import plain
    assert plain("Hawke’s Bay – Café") == plain("Hawkes Bay-cafe") == "hawkes bay cafe"
    assert not plain(" ’ ")
    raise SystemExit(main())
