#!/usr/bin/env python3
"""Check ramp identity, retained warnings and upstream failures offline."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/ramps.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0, failure=None):
    output = io.StringIO()
    with redirect_stdout(output), patch.object(cli.nzfetch, "fetch_text", return_value=page, side_effect=failure):
        assert cli.main([*args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    data = run()
    meta = data["meta"]
    assert meta["paging_complete"] and meta["total"] == meta["matched"] == 7 and "unknown" in meta["note"]
    assert "booking" in meta["launch_conditions"]
    assert "summer & winter" in data["results"][3]["description"]
    assert run("--ramp", "Sulphur Point")["results"] == data["results"][:2]
    pilot = run("--ramp", "PILOT")
    notes = pilot["meta"]["pilot_bay_and_mauao_notices"]
    assert len(notes) == 4 and "landslide" in notes[1] and "return" in notes[2] and "Mauao" in notes[-1]
    assert pilot["results"][0]["description"] == "tides and parking"
    for args in (["--ramp", "missing"], ["--ramp", " "], ["--page", "2"]):
        run(*args, code=2)
    for old in ("</html>", "damaged", "booking", "head room", "six lane", "warningMessage", "return",
                "Maritime exclusion zone", "combined", "<ul>", "</li>", "seven", "landslide"):
        run("--ramp", "Pilot", page=PAGE.replace(old, "", 1), code=6)
    for bad in ("", PAGE + '<a rel="next">', PAGE + PAGE):
        run(page=bad, code=6)
    run(failure=cli.nzfetch.Blocked("403"), code=4)
    run(failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run(failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
