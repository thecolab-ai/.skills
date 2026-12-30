#!/usr/bin/env python3
"""Audit the skill and exercise Gold Coast sections without network access."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402
from smoke_test import SAMPLE, VERSION, exercise_fixtures  # noqa: E402


def main():
    result = audit_skill(Path(__file__).resolve().parents[1])
    if result["ok"]:
        exercise_fixtures()
        result["checks"].append("closure_fixtures")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def check_empty():
    import io
    from contextlib import redirect_stdout

    import cli
    from unittest.mock import patch
    fixtures = Path(__file__).resolve().parents[1] / "tests/fixtures"
    for status, expected in ((429, 4), (403, 4), (503, 5)):
        error = {"error": {"code": status}}
        with patch.object(cli, "fetch_page", return_value=error), redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == expected
    index, page = [json.loads((fixtures / name).read_text()) for name in ("emptyids.json", "emptyrows.json")]
    replies = [VERSION, index, page, VERSION]
    # The earlier full-schema reply also confirms both arrays are empty.
    full = dict(SAMPLE[-1], features=[])
    with patch.object(cli, "fetch_page", side_effect=[VERSION, {"objectIds": []}, full, VERSION]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--json"]) == 0
        assert json.loads(out.getvalue())["results"] == []
    for ids, rows in [(dict(index, objectIds=None), page), (index, {"features": []}),
                      ({"objectIds": []}, page), (index, dict(full, fields=[])),
                      (index, dict(full, objectIdFieldName="another")),
                      (index, dict(page, uniqueIdField={"name": "OBJECTID", "isSystemMaintained": 1})),
                      (index, dict(page, exceededTransferLimit=True)), (index, SAMPLE[0]),
                      (dict(index, objectIds=[1]), page)]:
        with patch.object(cli, "fetch_page", side_effect=[VERSION, ids, rows, VERSION]), redirect_stdout(io.StringIO()):
            assert cli.main(["--json"]) == 6
    for flags in ([], ["--json"]):
        with patch.object(cli, "fetch_page", side_effect=replies), redirect_stdout(io.StringIO()) as out:
            assert cli.main([*flags]) == 0, out.getvalue()
        assert "No sections listed" in out.getvalue()
        if flags:
            data = json.loads(out.getvalue())
            assert data["results"] == []
            assert not data["meta"]["partial"]
            assert data["meta"]["source_url"] and data["meta"]["retrieved_at"]


def check_redirects():
    import cli
    from unittest.mock import patch
    from unittest import TestCase
    url = cli.QUERY + "returnIdsOnly=true&f=json"
    equivalent = cli.LAYER + "/query/?f=json&returnIdsOnly=true&where=1%3d1"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', 'application/json', equivalent)):
        assert cli.fetch_page(url) == {}
    for target in (cli.LAYER + "/query?f=json&returnIdsOnly=true", cli.QUERY + "returnIdsOnly=true"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(b'{}', 'application/json', target)):
            with TestCase().assertRaises(ValueError):
                cli.fetch_page(url)


def check_sections():
    import io
    from contextlib import redirect_stdout
    from copy import deepcopy
    from unittest.mock import patch
    import cli
    from smoke_test import run

    data = run(0, "--extent", "full–closure", "--category", "Spēcial Event",
               "--reference", "“trce/2026/202”", "--json")
    assert [r["object_id"] for r in data["results"]] == [1116]
    assert not data["meta"]["skipped_count"]
    for key in ("--extent", "--category", "--reference"):
        run(2, key, " ’ ", "--json")
    run(2, "--extent", "closure", "--json")
    run(2, "--category", "developer", "--extent", "full closure", "--json")

    for damage in ({"STREET": 0}, {"START_DATE": "unknown"}, {"COMMENTS": "\ufffd"},
                   {"CLOSURE_EXTENT": None}, {"FINISH_DATE": 1000000000000}):
        pages = deepcopy(SAMPLE)
        pages[1]["features"][1]["attributes"].update(damage)
        doc = run(0, "--format=geojson", pages=pages)
        m = doc["meta"]
        assert m["total"] == 4 and len(doc["features"]) == m["returned"] == 3
        assert m["partial"] and m["skipped_count"] == 1 and m["paging_complete"]
        assert m["skipped"][0]["object_id"] == 1116 and m["skipped"][0]["reference"] == "TRCE/2026/202"
        miss = run(6, "--reference", "TRCE/2026/202", "--json", pages=pages)
        assert miss["meta"]["skipped_count"] == 1
    pages = deepcopy(SAMPLE)
    pages[1]["features"][0]["geometry"]["paths"] = []
    doc = run(0, "--json", pages=pages)
    assert doc["meta"]["skipped"][0]["object_id"] == 1041
    index = {"objectIds": [1, 5, 1041, 1116]}
    with patch.object(cli, "PAGE", 2), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli, "fetch_page", side_effect=[
                VERSION, dict(index, objectIdFieldName="ANOTHER_ID"), *SAMPLE, VERSION]):
        assert cli.main(["--json"]) == 6
    assert not json.loads(out.getvalue())["results"]
    duplicate = deepcopy(SAMPLE)
    duplicate[1]["fields"].insert(0, {"name": "OBJECTID", "type": "esriFieldTypeString"})
    run(6, "--json", pages=duplicate)
    with patch.object(cli, "PAGE", 2), redirect_stdout(io.StringIO()) as out, \
            patch.object(cli, "fetch_page", side_effect=[VERSION, index, *pages, VERSION]):
        assert cli.main(["--street", "Cavill"]) == 0
    assert "Skipped 1" in out.getvalue() and "1041" in out.getvalue() and "Cavill Avenue" in out.getvalue()
    pages = deepcopy(SAMPLE)
    for page in pages:
        for feature in page["features"]:
            feature["attributes"]["ACTIVE_CLOSURE"] = "?"
    run(6, "--json", pages=pages)


if __name__ == "__main__":
    check_sections()
    check_redirects()
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bay–Ōtaki") == cli.plain("Hawkes Bay-Otaki") == "hawkes bay otaki"
    raise SystemExit(main())
