#!/usr/bin/env python3
"""Audit the skill and exercise Brisbane clearways without network access."""
import json
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli
from contract_test import audit_skill  # noqa: E402
from smoke_test import exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        assert "Stale" in exercise_fixtures()["meta"]["warning"]
        result["checks"].append("clearway_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_empty():
    import io
    from contextlib import redirect_stdout

    from copy import deepcopy
    from smoke_test import SAMPLE, BOX

    info, rows = deepcopy(SAMPLE)
    empty = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/empty.json").read_text())
    info["metas"]["default"]["records_count"] = 0
    canonical = cli.URL + "/exports/json/?limit=-1&select=objectid%2Ccategory%2Coperational_time%2Cshape_length%2Cgeo_shape"
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
                    (json.dumps(info).encode(), "", cli.URL), (json.dumps(empty).encode(), "", canonical)]):
            assert cli.main(["--bbox", BOX] + flags) == 0, out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == [] and data["meta"]["source_url"]
        assert "listed" in out.getvalue()
    for final in (canonical.split("?")[0], canonical + "&limit=1"):
        replies = [(json.dumps(info).encode(), "", cli.URL), (json.dumps(empty).encode(), "", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies), redirect_stdout(io.StringIO()):
            assert cli.main(["--bbox", BOX, "--json"]) == 6
    info["metas"]["default"]["records_count"] = len(rows)
    rows[0] = {}
    with patch.object(cli, "fetch_json", side_effect=[info, rows]), redirect_stdout(io.StringIO()):
        assert cli.main(["--bbox", "151,-27,152,-26", "--json"]) == 6


def check_line_details():
    import io
    from contextlib import redirect_stdout
    from copy import deepcopy
    from smoke_test import SAMPLE, BOX

    info, rows = deepcopy(SAMPLE)
    custom = info["metas"]["custom"] = {"data-temporal-coverage-to-custom": "2026-12-20",
                                        "update-due-custom": "2027-01-20"}
    rows[0]["shape_length"] = 297.80834486470957

    def lookup(*flags, expected=0):
        with patch.object(cli, "fetch_json", side_effect=[info, rows]), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["--bbox", BOX, *flags]) == expected, out.getvalue()
        return out.getvalue()

    data = json.loads(lookup("--format=geojson"))
    assert data["features"][0]["properties"]["shape_length"] == rows[0]["shape_length"]
    assert data["meta"]["coverage_to"] == "2026-12-20" and data["meta"]["update_due"] == "2027-01-20"
    text = lookup()
    assert "297.808" in text and "2027-01-20" in text and "Units unspecified" in text
    # Either optional catalogue date can be unpublished independently.
    for missing, remaining in (("update-due-custom", "coverage_to"),
                               ("data-temporal-coverage-to-custom", "update_due")):
        saved = custom.pop(missing)
        m = json.loads(lookup("--json"))["meta"]
        assert m["returned"] == 5 and set(m) & {"coverage_to", "update_due"} == {remaining}
        assert m[remaining] in lookup()
        custom[missing] = saved
    info["metas"]["custom"] = {"update-due-custom": None}
    assert json.loads(lookup("--json"))["meta"]["returned"] == 5
    info["metas"]["custom"] = custom
    custom["update-due-custom"] = "2026-12-21"
    now = cli.datetime(2026, 12, 21, 15, tzinfo=cli.timezone.utc)
    assert "Stale" in cli.parse(info, rows, cli.parse_bbox(BOX), now)["meta"]["warning"]
    custom["update-due-custom"] = "2026-12-19"
    lookup("--json", expected=6)
    custom["update-due-custom"] = "2027-01-20"
    rows[0]["shape_length"] = "unknown"
    m = json.loads(lookup("--json"))["meta"]
    assert m["skipped_count"] == 1 and "ID 1" in m["skipped"][0] and m["returned"] == 4
    for row in rows:
        if row["category"] == "Clearway":
            row.pop("operational_time", None)
        row.pop("shape_length", None)
    lookup("--json", expected=6)


def check_catalogue_flags():
    url = cli.URL
    for flags in ({"links": {"next": "page2"}}, {"links": [{"rel": "next", "href": "page2"}]},
                  {"data_visible": "false"}):
        body = json.dumps(dict(flags, metas={"default": {"records_count": 0}})).encode()
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "application/json", url)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_json(url)


if __name__ == "__main__":
    check_catalogue_flags()
    check_line_details()
    check_empty()
    raise SystemExit(main())
