#!/usr/bin/env python3
"""Check published treatment fees and conditions."""
from pathlib import Path
from unittest.mock import patch

import cli

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/fees.html").read_text()


def sample(group, page=PAGE):
    with patch.object(cli, "fetch_text", side_effect=[page]):
        return cli.lookup([group])


def fixtures():
    data = sample("consultations")
    assert data["meta"]["gst"] == "included" and data["meta"]["updated_date"] is None
    assert data["results"][1]["cells"] == ["Sample visit", "$300"]
    one, two = sample("tests")["results"]
    assert one["cells"][1] == "from $1,200" and one["context"] != two["context"]
    data = sample("non-ivf")
    assert not data["meta"]["partial"] and len(data["meta"]["conditions"]) == 2
    assert data["results"][2]["cells"][1:] == ["from $1,200", "$30 to $70"]
    assert data["results"][-1]["heading"] == "What is included?"


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture fee and condition fixtures")
    data = cli.lookup(["ivf"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
        else:
            print("[FAIL]", data["error"]["message"])
            raise SystemExit(1)
    else:
        assert data["meta"]["returned"] and data["meta"]["paging_complete"]
        print("[PASS] live IVF rows", len(data["results"]), "skipped", data["meta"]["skipped"])
