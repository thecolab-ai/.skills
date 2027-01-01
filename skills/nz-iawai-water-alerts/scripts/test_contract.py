#!/usr/bin/env python3
"""Verify area and reference agreement and failure handling offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures"
AREA, ZERO, TWO = [(FIX / f"{k}.html").read_text(encoding="utf-8") for k in ("hamilton", "zero", "two")]


def run(area=AREA, detail=ZERO, name="hamilton", code=0):
    out = io.StringIO()
    with redirect_stdout(out), patch.object(cli, "fetch", side_effect=[area, detail]) as fetch:
        assert cli.main([name, "--json"]) == code
    data = json.loads(out.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
        if code == 2:
            fetch.assert_not_called()
    else:
        assert fetch.call_count == 2 and data["meta"]["paging_complete"]
        assert fetch.call_args.args[0] == data["results"][0]["level_url"]
        assert "unknown" in data["meta"]["note"] and "latest_data" not in data["meta"]
    return data


def checks():
    for area, expected in (("hamilton-city", 0), ("waikato", 6)):
        redirected = AREA.replace('/hamilton-city"', '/hamilton-city/"')
        replies = [(redirected.encode(), "text/html", cli.BASE + "/" + area + "/"),
                   (ZERO.encode(), "text/html", cli.BASE + "/alert-level-0/")]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert cli.lookup(["hamilton"]).get("error", {}).get("code", 0) == expected
    row = run()["results"][0]
    assert row["displayed_level"] == "Save wai" and row["headline"] == "Use water sensibly."
    district = AREA.replace("hamilton-city", "waikato").replace("Hamilton City", "Waikato District")
    district = district.replace("Hamilton", "Waikato District")
    assert run(district, name="Waikato")["results"][0]["area"] == "Waikato District"
    run(detail=ZERO + '<link rel = "nofollow NEXT" href="?p=2">', code=6)
    alert = AREA.split("<section>")[0] + "<section>" + TWO.split("<section>")[1]
    assert run(alert, TWO)["results"][0]["displayed_level"] == "Alert level 2"
    hidden = AREA.replace("<section>", "<!--<section>", 1).replace("</section>", "</section>-->", 1)
    for bad in (hidden, "", AREA[:-10], AREA + AREA, district, AREA.replace("IAWAI", "Other"),
                AREA.replace("save-wai", "invalid"), AREA + '<a rel="next">', alert):
        run(bad, code=6)
    for bad in ("", TWO, ZERO.replace("sensibly", "sparingly"), ZERO.replace("level-0", "level-1")):
        run(detail=bad, code=6)
    for label in ("Hamilton City", "“Hāmilton–City”", "IAWAI — Hamilton City"):
        assert run(AREA.replace(" - You're", " – You’re"), name=label)["results"][0]["area"] == "Hamilton City"
    assert run(district, name="Wāikato District")["results"][0]["area"] == "Waikato District"
    for other in ("waipa", "Waikato Waters", "Hamilton District", "‘’"):
        run(name=other, code=2)
    extra = ('<section><div class="cms-content"><div class="mb-5"><h2>Example hours</h2>'
             '<p>Sprinklers <strong>6–8pm</strong>.</p><h2>Commercial</h2><ul><li>Exceptions</li></ul>'
             '</div><p>Unrelated</p></div></section>')
    local = alert.replace("</html>", extra + "</html>")
    ref = TWO.replace("</html>", extra.replace("6–8", "6-8") + "</html>")
    groups = run(local, ref)["results"][0]["published_sections"]
    assert groups == [dict(heading="Example hours", lines=["Sprinklers 6–8pm."]),
                      dict(heading="Commercial", lines=["Exceptions"])]
    wrapped = local.replace("Sprinklers ", "Sprinklers<br>")
    assert run(wrapped, ref)["results"][0]["published_sections"] == groups
    run(local, ref.replace("6-8", "6 8"), code=6)
    run(local, ref.replace("6-8", "6 – 8"))
    for changed in (ref.replace("6-8", "4-8"), ref.replace("mb-5", "other"), TWO):
        run(local, changed, code=6)
    run(cli.nzfetch.Blocked("403"), code=4)
    run(detail=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="30")
    assert run(detail=limited, code=4)["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
