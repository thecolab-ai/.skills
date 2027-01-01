"""Public sports ground listings, missing labels and incomplete map coverage."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
INDEX = {"objectIdFieldName": "OBJECTID", "objectIds": [3, 5, 6]}


def invoke(name, source, *args, code=0):
    out = io.StringIO()
    with patch.object(cli, "fetch_text", side_effect=[source]), \
            patch.object(cli, "fetch_json", side_effect=[INDEX, source]), redirect_stdout(out):
        assert cli.main([name, *args, "--json"]) == code, out.getvalue()
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return data


def check_fixtures():
    for key in ("selwyn", "marlborough"):
        page = (FIXTURES / (key + ".html")).read_text(encoding="utf-8")
        data = invoke(key, page)
        m, rows = data["meta"], data["results"]
        assert m["total"] == len(rows) == m["returned"] == 2 and "latest_data" not in m
        assert rows[0]["listed_status"] == "Open" and m["paging_complete"]
        if key == "selwyn":
            assert rows[1]["sports"] == "Football" and rows[1]["notes"] == "Field two" and not m["partial"]
        else:
            assert rows[1]["listed_status"] is None and m["partial"] and m["unknown_status"] == ["Other Park"]
        assert invoke(key, page, "--search", "sample")["results"] == rows[:1]
        assert invoke(key, page, "--search", "absent")["meta"]["no_match"]
        for bad in (page.replace("Sample", "<s>Sample</s>"), page.replace("Sample", "�"),
                    page.replace("<tbody><tr>", "<tbody><tr hidden>"), page.replace("</td>", "</td><td></td>", 1)):
            data = invoke(key, bad)
            assert data["meta"]["partial"] and data["meta"]["skipped_count"] == 1
            assert data["results"] == rows[1:]
        for bad in ("", page[:-12], page + page, page.replace("Status", "Old status"), page + '<a rel="next">'):
            invoke(key, bad, code=6)

    obj = json.loads((FIXTURES / "fields.json").read_text(encoding="utf-8"))
    data = invoke("Whangārei", obj)
    m, rows = data["meta"], data["results"]
    assert m["total"] == 3 and not m["partial"] and m["paging_complete"]
    assert rows[0]["listed_status"] == "Closed - Maintenance" and rows[0]["inspection"].endswith("+13:00")
    assert rows[1]["ground"] is None and rows[1]["inspection"].endswith("+12:00")
    assert rows[2]["inspection"] is None and rows[2]["listed_status"] == "Non-Council managed"
    assert invoke("whangarei", obj, "--search", "kowhai")["results"] == rows[1:2]
    for column, term in (("Ground_Name", "sample"), ("Field_Name", "north")):
        damaged = deepcopy(obj)
        del damaged["features"][0]["attributes"][column]
        invoke("whangarei", damaged, "--search", term, code=6)
        other = "north" if column == "Ground_Name" else "sample"
        found = invoke("Whangārei", damaged, "--search", other)
        assert found["meta"]["partial"] and found["meta"]["total"] == 3
        assert found["results"][0]["field_id"] == 3
    bad = deepcopy(obj)
    bad["features"][0]["attributes"]["Field_Status"] = "alien"
    assert invoke("whangarei", bad)["meta"]["unknown_count"] == 1
    bad["features"].pop()
    data = invoke("whangarei", bad)
    assert data["meta"]["partial"] and not data["meta"]["paging_complete"] and "6" in data["meta"]["skipped"][0]
    for bad in ({"error": {}}, dict(obj, exceededTransferLimit=True), dict(obj, error={}),
                dict(obj, fields=[]), dict(obj, features=[])):
        invoke("whangarei", bad, code=6)
    invoke("not-a-council", "", code=2)
    invoke("selwyn", "", "--search", " ", code=2)
    invoke("marlborough", cli.nzfetch.Blocked("405"), code=4)
    invoke("whangarei", cli.nzfetch.FetchError("timeout"), code=5)
    limited = invoke("selwyn", cli.nzfetch.RateLimited("429", retry_after="45"), code=4)
    assert limited["error"]["retry_after"] == "45"


def main():
    check_fixtures()
    print("[PASS] fixture tables, coverage, missing labels, dates, filters and failures")
    data = cli.lookup(["selwyn"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] live", data["error"]["message"])
        return 0
    assert "error" not in data and not data["meta"]["skipped"], data.get("error")
    assert data["results"] or "No grounds listed" in data["meta"]["conditions"]
    print("[PASS] live Selwyn sports grounds", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
