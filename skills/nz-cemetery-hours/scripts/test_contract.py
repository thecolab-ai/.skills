#!/usr/bin/env python3
"""Exercise four reduced schedules with example times."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = {k: (ROOT / "tests/fixtures" / (k + ".html")).read_text(encoding="utf-8") for k in cli.SOURCES}


def run(name, code=0, source=None, final=None):
    reply = PAGES.get(name) if source is None else source
    if isinstance(reply, str):
        reply = (reply.encode(), "text/html", final or cli.SOURCES[name][1])
    output = io.StringIO()
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply]) as get, \
            redirect_stdout(output):
        assert cli.main([name, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert get.call_count == int(name in cli.SOURCES)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["latest_data"] is None and data["meta"]["partial"]
        assert data["meta"]["time_zone"] == "Pacific/Auckland"
        assert data["meta"]["total"] == len(data["results"])
        assert "Office" not in str(data["results"]) and "noon" not in str(data["results"])
    return data


def checks():
    pn, = run("palmerston-north")["results"]
    assert "Ashhurst" in pn["site"] and "9am to 5pm" in pn["rules"][-1]
    gates, = run("upper-hutt")["results"]
    assert gates["access"] == "gates" and gates["rules"][1].endswith("7pm.")
    park, = run("tauranga")["results"]
    assert park["site"] == "Pyes Pā Memorial Park" and "6:30pm (winter)" in park["rules"][0]
    visit, cars = run("waipa")["results"]
    for spelling in ("Waipā", "Waipa\u0304"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                PAGES["waipa"].encode(), "text/html", cli.SOURCES["waipa"][1])):
            assert cli.lookup([spelling])["results"] == [visit, cars]
    assert "24 hours" in visit["rules"][0] and "8.30pm" in cars["rules"][2]
    assert cars["access"] == "vehicle gates" and "Hautapu" in cars["site"]
    for council, sites in {
        "palmerston-north": ["“Terrace End”", "Kelvin–Grove Cemetery", "Ashhurst"],
        "upper-hutt": ["Akatārawa Cemetery", "Upper–Hutt"],
        "tauranga": ["Pyes Pa", "Pyes Pā Memorial Park"],
        "waipa": ["Te Awamutu", "Hautapu", "Leamington Cemetery"],
    }.items():
        expected = run(council)["results"]
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(
                PAGES[council].encode(), "text/html", cli.SOURCES[council][1])):
            for site in sites:
                assert cli.lookup([site])["results"] == expected
    run("Bunnythorpe Cemetery", 2)
    run("missing", 2)
    run("waipa", final=cli.SOURCES["waipa"][1] + "/")
    run("waipa", 6, final=cli.SOURCES["tauranga"][1])
    for k, s in PAGES.items():
        for bad in ("", s[:-12], s.replace("</html>", '<a rel="next"></a></html>'),
                    s.replace("</html>", "<p>Temporary closure</p></html>")):
            run(k, 6, bad)
    for key, old in (("upper-hutt", "During daylight saving"), ("tauranga", "7:30pm"),
                     ("palmerston-north", "rest of the year")):
        run(key, 6, PAGES[key].replace(old, ""))
    for broken, good, missing in (("Winter:", visit, "vehicle gates"), ("8.30pm", visit, "vehicle gates"),
                                  ("24 hours", cars, "visiting hours")):
        data = run("waipa", source=PAGES["waipa"].replace(broken, ""))
        assert data["results"] == [good] and data["meta"]["skipped_count"] == 1
        assert missing in data["meta"]["skipped"][0] and missing in data["meta"]["note"]
    run("waipa", 6, PAGES["waipa"].replace("24 hours", "").replace("Winter:", ""))
    assert len(run("waipa", source=PAGES["waipa"].replace("–", "-"))["results"]) == 2
    run("waipa", 4, cli.nzfetch.Blocked("405"))
    refusal = cli.nzfetch.UnexpectedReply("HTTP 405 from " + cli.SOURCES["waipa"][1])
    refusal.status = 405
    assert "blocked" == run("waipa", 4, refusal)["error"]["type"]
    run("tauranga", 5, cli.nzfetch.FetchError("timeout"))
    assert run("upper-hutt", 4, cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
