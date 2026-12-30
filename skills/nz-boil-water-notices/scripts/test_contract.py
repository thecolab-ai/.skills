#!/usr/bin/env python3
"""Exercise each supplier layout with substituted details and dates."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = {k: (ROOT / "tests/fixtures" / (k + ".html")).read_text(encoding="utf-8") for k in cli.SOURCES}


def run(name, code=0, source=None, today=datetime(2026, 12, 26, tzinfo=cli.NZ)):
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, \
            patch.object(cli, "fetch_page", side_effect=[SAMPLES.get(cli.fold(name)) if source is None else source]) as get, \
            redirect_stdout(output):
        clock.now.return_value = today
        assert cli.main([name, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    assert get.call_count == int(cli.fold(name) in cli.SOURCES)
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["paging_complete"]
        assert data["meta"]["total"] == len(data["results"]) + data["meta"].get("skipped_count", 0)
    return data


def checks():
    kh = run("kaikoura-hurunui")
    first, second = kh["results"]
    assert first["date"] == "2023-06-12" and first["time"] == "1604" and second["time"] == "09:00"
    assert "latest_data" not in kh["meta"] and "safety" in kh["meta"]["warning"]
    for alias in ("‘Kaikōura – Hurunui’", "Kaikōura", "Hurunui", "Kaikōura Hurunui Water Services"):
        assert run(alias)["results"] == kh["results"]
    for bad in ("", "25:90"):
        partial = run("kaikoura-hurunui", source=SAMPLES["kaikoura-hurunui"].replace("09:00", bad))
        assert partial["results"] == [first] and partial["meta"]["partial"]
        assert partial["meta"]["skipped_count"] == 1 and "Second sample" in partial["meta"]["skipped"][0]
    run("kaikoura-hurunui", 6, SAMPLES["kaikoura-hurunui"].replace("1604", "").replace("09:00", ""))
    m = run("mackenzie")
    ongoing, = m["results"]
    assert ongoing["links"] == ["https://www.mackenzie.govt.nz/example.pdf"]
    assert "Updated July" in ongoing["text"] and "Temporary: None listed" in m["meta"]["warning"]
    assert "There are no temporary Boil Water Notices" in m["meta"]["warning"]
    assert m["meta"]["latest_data"].endswith("+13:00")
    assert run("Mackenzie District Council")["results"] == [ongoing]
    assert ongoing["affected_area"] == "Example supply"
    assert ongoing["advisory_date"] == "June 2024" and ongoing["updated"] == "July 2025"
    for changed in ("Smarch 2025", "July 2025</p><p>Updated May 2025"):
        notice, = run("mackenzie", source=SAMPLES["mackenzie"].replace("July 2025", changed))["results"]
        assert "updated" not in notice and "Updated" in notice["text"]
        assert notice["advisory_date"] == "June 2024"
    empty = "<p>There are no temporary Boil Water Notices in place at this time.</p>"
    bad = "<h5>Boil Water Notice: Other supply</h5><p>Damaged</p>"
    partial = run("mackenzie", source=SAMPLES["mackenzie"].replace(empty, bad))
    assert partial["results"] == [ongoing] and "None listed" not in partial["meta"]["warning"]
    assert partial["meta"]["skipped_count"] == 1 and "Other supply" in partial["meta"]["skipped"][0]
    assert partial["meta"]["statements"] == []
    ash, = run("ashburton")["results"]
    assert "permanent" in ash["text"] and "Other restrictions" not in ash["text"]
    assert run("Ashburton District")["results"] == [ash]
    assert ash["affected_area"] == "Sample" and ash["notice_type"] == "permanent boil water notice"
    restrictions = SAMPLES["ashburton"].replace("Other restrictions", "Water unavailable during repairs")
    assert run("ashburton", source=restrictions)["results"] == [ash]
    multiple = SAMPLES["ashburton"].replace("<strong>Sample", "<strong>One</strong> - temporary boil water notice<br /><strong>Sample")
    assert "affected_area" not in run("ashburton", source=multiple)["results"][0]
    for name in ("mackenzie", "ashburton"):
        with patch.object(cli, "fetch_page", return_value=SAMPLES[name]), redirect_stdout(io.StringIO()) as out:
            assert cli.main([name]) == 0
        assert run(name)["results"][0]["text"] in out.getvalue()
    current = run("tararua")
    assert not current["results"] and "None listed" in current["meta"]["warning"]
    assert current["meta"]["statements"] == ["There are currently no Boil Water Notice issued"]
    run("missing", 2)
    for k, s in SAMPLES.items():
        run(k, 6, s.replace("<h1", "Data unavailable<h1", 1))
        future = s.replace("2026" if k == "tararua" else "2025", "2099").replace("2023", "2099")
        for bad in ("", s[:-12], future, s + '<a rel="next">', s + s, s.replace("<h1", "Service unavailable<h1")):
            run(k, 6, bad)
    for k, marker in (("kaikoura-hurunui", "Affected Area"),
                      ("tararua", "Previous"), ("ashburton", "permanent boil water notice"),
                      ("mackenzie", "Water Supply Advisory"), ("mackenzie", "There are no temporary")):
        run(k, 6, SAMPLES[k].replace(marker, ""))
    run("mackenzie", 4, cli.nzfetch.Blocked("403"))
    run("mackenzie", 5, cli.nzfetch.FetchError("timeout"))
    assert run("mackenzie", 4, cli.nzfetch.RateLimited("429", retry_after="30"))["error"]["retry_after"] == "30"


def check_empty():
    import re
    empty = re.sub(r"<tr><td>\d.*?</tr>", "", SAMPLES["kaikoura-hurunui"])
    run("kaikoura-hurunui", 6, empty)
    run("kaikoura-hurunui", 6, empty.replace("</tbody>", "Error</tbody>"))
    canonical = cli.SOURCES["ashburton"][1].replace("%2C", ",")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(SAMPLES["ashburton"].encode(), "text/html", canonical)):
        assert cli.lookup(["ashburton"])["meta"]["total"] == 1
    current = SAMPLES["tararua"]
    wrong = cli.SOURCES["tararua"][1] + "/previous"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(current.encode(), "text/html", wrong)):
        assert cli.lookup(["tararua"])["error"]["code"] == 6
    run("tararua", 6, current.replace("<h2>Current", "<section hidden><h2>Current")
        .replace("</html>", "</section></html>"))
    run("tararua", 6, current.replace("<h2>Current",
        '<style>.old-notices { display: none }</style><section class="old-notices"><h2>Current')
        .replace("</html>", "</section></html>"))
    run("tararua", 6, current.replace("<h1>", "<p>Service unavailable</p><h1>"))
    run("tararua", 6, current.replace("There are currently no Boil Water Notice issued", "No active boil water notices"))
    active = current.replace("There are currently no Boil Water Notice issued", "Boil water notice for Example")
    assert run("tararua", source=active)["results"][0]["text"] == "Boil water notice for Example"
    cleared = re.sub(r"<p><strong>.*?</strong></p><hr />", "", current)
    for bad in (cleared, current.replace("</html>", "Service unavailable</html>"),
                current.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>'),
                current.replace("</html>", "<a rel=next>Next</a></html>"),
                current.replace("</html>", "<h2>Current Boil Water Notices:</h2></html>")):
        run("tararua", 6, bad)
    assert "currently no Boil Water Notice issued" in run("tararua")["meta"]["warning"]
    run("tararua", 6, current.replace("<p><strong>", "<script>").replace("</strong></p>", "</script>"))
    one = SAMPLES["mackenzie"]
    run("mackenzie", 6, one.replace("</html>", "Water alerts unavailable</html>"))
    blank = re.sub(r"<h5>.*?(?=<p style)", "", one, flags=re.S)
    run("mackenzie", 6, blank)
    run("mackenzie", 6, re.sub(r"<p>There are no temporary.*?</p>", "", one))
    run("mackenzie", 6, one.replace("<p>There are no", "<p><!-- There are no").replace("time.</p>", "time. --></p>"))


if __name__ == "__main__":
    check_empty()
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
