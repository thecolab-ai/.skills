#!/usr/bin/env python3
"""Verify chunk framing and published units."""
from datetime import date
import json
from pathlib import Path
import cli


def fixture():
    item = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    for key, size in (("notes", 7), ("exclusions", 5)):
        rows = item["resourceRecoveryContent"][key][0]["children"]
        rows.extend({"type": "li", "children": [{"text": f"{key} {i}"}]} for i in range(1, size))
    data = json.dumps(item, separators=(",", ":"))
    cut = data.index("resourceRecoveryContent") + 5
    scripts = "".join("<script>self.__next_f.push(" + json.dumps([1, chunk], separators=(",", ":"))
                      + ")</script>" for chunk in (data[:cut], data[cut:]))
    return "<html><title>Patiki Example</title>" + scripts + "</html>"


if __name__ == "__main__":
    assert len(cli.parse(fixture(), "patiki", date.today())[0]) == 13
    print("[PASS] fixture")
    data = cli.lookup(["wiri"])
    if "error" in data:
        if data["error"]["code"] in (4, 5):
            print("[SKIP]", data["error"]["message"])
            raise SystemExit(0)
        print("[FAIL]", data["error"]["message"])
        raise SystemExit(1)
    assert len(data["results"]) == data["meta"]["listed"] == 17
    print("[PASS] live Wiri", data["meta"]["total"], data["meta"]["latest_data"])
