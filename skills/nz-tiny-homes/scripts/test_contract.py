#!/usr/bin/env python3
"""Check model prices, dimensions, exclusions, structure and upstream failures."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from skill_metadata import load_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())["html"]


def check(source=PAGE, code=0, args=()):
    out = io.StringIO()
    with patch.object(cli, "SIZES", {1: {50}, 2: {70}}), patch.object(cli.nzfetch, "fetch_text", side_effect=[source]), redirect_stdout(out):
        actual = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert actual == code, data.get("error")
    meta = data["meta"]
    assert meta["retrieved_at"].endswith("Z") and meta["source_url"] == cli.BASE
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
        return data["error"]
    assert len(data["results"]) == meta["returned"] and meta["total"] == 2
    assert "latest_data" not in meta and len(meta["excluded"]) == 8
    return data


def check_fixtures():
    assert load_skill(ROOT).metadata["thecolab.pack"] == "nz-commercial-web"
    a, b = check()["results"]
    assert a["home_nzd_incl_gst"] == 166500 and a["dimensions_m"] == "14.0 × 3.6"
    assert b["width_note"] == "double width" and b["floor_area_sqm"] == 70
    assert check(args=["--beds", "2", "--sqm", "70"])["results"] == [b]
    for old, new in (("1-Bed", "2-Bed"), ("$166,500", "$166,50"), ("incl. GST", "plus GST"),
                     ("&times;", ""), ("Example 1", "Example 2"), ("typical site", ""),
                     ("<li>", "<td>"), ("</html>", ""), ("50m2/", "51m2/"),
                     ("</html>", '<a rel="next"></a></html>'), ("$77k", "unknown"),
                     ("</html>", "<link href='/pricing/2' rel=next></html>"),
                     ("</html>", '<a href="/pricing/2">Next</a></html>')):
        assert old in PAGE
        check(PAGE.replace(old, new, 1), 6)
    check("", 6)
    for args in (["--page", "2"], ["--beds", "0"], ["--sqm", "45"], ["--beds", "1", "--sqm", "70"]):
        check(code=2, args=args)
    check(cli.nzfetch.Blocked("blocked"), 4)
    check(cli.nzfetch.FetchError("unavailable"), 5)
    assert check(cli.nzfetch.RateLimited("429", retry_after="45"), 4)["retry_after"] == "45"


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        check_fixtures()
        result["checks"].append("pricing, dimensions, exclusions and failures")
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
