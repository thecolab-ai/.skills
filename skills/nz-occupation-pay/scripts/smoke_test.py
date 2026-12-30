#!/usr/bin/env python3
"""Exercise the published page structure and one live category."""
from pathlib import Path
import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text(encoding="utf-8")
PAGE = '<script id="__NEXT_DATA__" type="application/json">' + SAMPLE + '</script>Showing career ideas 1-2 of 2</html>'
URL = cli.INDEX + "/106-electrical"


def fixtures():
    result = cli.parse(PAGE, URL, "kaimahi hiko")
    electrician, = result["results"]
    assert electrician["title"] == "Electrician"
    assert electrician["most_common_low_nzd"] == 66000 and electrician["most_common_high_nzd"] == 107000
    assert result["meta"]["total"] == 2 and result["meta"]["latest_data"] == "2026-10-09"
    assert result["meta"]["estimate_date"] is None and not result["meta"]["partial"]
    assert cli.parse(PAGE, URL, "no such job")["error"]["code"] == 2


if __name__ == "__main__":
    fixtures()
    print("[PASS] fixture: names and annual middle bounds")
    result = cli.run(["pay", "106-electrical", "--json"])
    if "error" in result:
        error = result["error"]
        if error["code"] in (4, 5):
            print("[SKIP]", error["message"])
        else:
            print("[FAIL]", error["message"])
            raise SystemExit(1)
    else:
        meta = result["meta"]
        assert meta["returned"] == len(result["results"]) > 0
        assert meta["returned"] + meta["skipped_count"] == meta["total"]
        print("[PASS] live electrical category", meta["returned"], "skipped", meta["skipped_count"])
