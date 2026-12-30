#!/usr/bin/env python3
"""Check two synthetic locations, then read the live directory."""
import json
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
PAGE = ('<html><div class="notification-block hidden isEnabled"><div><p>Holiday break</p></div>'
        '<button aria-label="Close">close</button></div><div api-url="/api/search/locations"></div></html>')


def fixture(name="testville", data=SAMPLE, page=PAGE):
    with patch.object(cli, "fetch", side_effect=[page, json.dumps(data)]):
        return cli.lookup([name])


def check():
    doc = fixture("VILLE")
    a, b = doc["results"]
    assert doc["meta"]["service_notices"] == ["Holiday break"]
    assert a["visit_note"] is None and a["wheelchair_access_flag"] is True
    assert b["service"] == "Mobile Van" and b["address"] == "Example site 2 Test Road"
    assert b["schedule"]["days"] == [{"day": "Friday", "hours": "9am-1pm", "note": "Selected dates"}]
    assert b["schedule"]["notes"] == "May vary" and b["visit_note"] == "Planned for March 2028"


if __name__ == "__main__":
    check()
    print("[PASS] fixture duplicate titles, mobile visits and schedule exceptions")
    reply = cli.lookup(["Wollongong"])
    code = reply.get("error", {}).get("code", 0)
    if code in (4, 5):
        print("[SKIP]", reply["error"]["message"])
    elif code:
        print("[FAIL]", reply["error"]["message"])
        raise SystemExit(code)
    else:
        assert reply["meta"]["paging_complete"] and reply["results"]
        assert all("Wollongong" in r["name"] and r["address"] for r in reply["results"])
        print("[PASS] live directory", reply["meta"]["listed"], "locations")
