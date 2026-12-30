#!/usr/bin/env python3
"""Exercise missing seasons, ambiguous units and collection conditions."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from unittest.mock import patch

from smoke_test import ROOT, INDEX, POWER, TENT, TERMS, cli, fixture, run
from contract_test import audit_skill


if __name__ == "__main__":
    report = audit_skill(ROOT)
    fixture()
    # The first edit is later in UTC despite its earlier wall-clock time.
    later = "2026-09-19T01:00:00+00:00"
    mixed = INDEX.replace("2026-09-19T09:27:05+12:00", later, 1)
    assert run(index=mixed)["meta"]["latest_data"] == later
    powered = POWER.replace("&#8211;", "—").replace("5-15", "5–15").replace(
        "</li>", "</li><li>All sites have access to shared facilities including showers.</li>", 1)
    tent = TENT.replace("01 May – 30", "01 May-30").replace(
        "</p>", "</p><p>Includes access to shared facilities: kitchen.</p><p>Paid Laundry facilities</p>", 1)
    doc = run(power=powered, tent=tent)
    assert not doc["meta"]["partial"] and doc["meta"]["returned"] == 6
    assert doc["results"][0]["season"].startswith("01 October —")
    assert doc["results"][-1]["season"].startswith("01 May-30")
    assert "showers" in doc["results"][0]["facilities"][0]
    assert doc["results"][-1]["facilities"] == ["Includes access to shared facilities: kitchen.", "Paid Laundry facilities"]
    run(6, power=POWER.replace("01 October", "New").replace("Peak Season", "Other").replace("01 May", "New"))
    with patch.object(cli, "fetch", side_effect=[INDEX, TERMS, powered, tent]), \
            patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(io.StringIO()) as out:
        clock.now.return_value = datetime(2026, 12, 24, tzinfo=cli.NZ)
        assert cli.main([]) == 0
    assert "Paid Laundry facilities" in out.getvalue() and "showers" in out.getvalue()
    for key, body in (("index", INDEX), ("terms", TERMS), ("power", POWER), ("tent", TENT)):
        run(6, **{key: (body.encode(), "text/html", cli.BASE + "/offline")})
    for arg in ("tent", "--date", "--page", "--limit", "--js"):
        run(2, args=[arg])
    with redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--unknown", "--json"]) == 2
    assert json.loads(out.getvalue())["error"]["code"] == 2
    for bad in ("", INDEX.replace("2026", "2030"), INDEX.replace("lastmod", "date")):
        run(6, index=bad)
    for bad in ("", TERMS.replace("Minimum", "Maximum"), TERMS.replace("surcharge", "payment"),
                TERMS.replace("2%", "<s>2%</s>"), TERMS.replace("1 Family", "two groups")):
        run(6, terms=bad)
    for bad in ("", TENT, POWER * 2, POWER[:-10], POWER + "<a rel='next'>", POWER.replace("EWOF", ""),
                POWER.replace("Seasonal Rates", "Closed")):
        run(6, power=bad)
    for old, new in (("$60", "$60.0"), ("$60", "$0"), ("$60", "$60�"), ("$60", "<del>$60</del>"),
                     ("$70", "<b hidden>$70</b>"), ("$70", "<!--$70-->"), ("2 adults.", "1 child."),
                     ("$15/night", "$15/week"), ("years free", "years"), ("Peak Season)", "holiday)"),
                     ("01 May", "31 May"), ("$50", "")):
        doc = run(power=POWER.replace(old, new, 1))
        assert doc["meta"]["partial"] and doc["meta"]["returned"] == 5
        assert doc["results"][-1]["base_per_night"] == "$23"
    first = re.search(r"<p><strong>01 October.*?</p>", TENT)[0]
    for replacement in ("", first * 2):
        m = run(tent=TENT.replace(first, replacement))["meta"]
        assert m["partial"] and m["returned"] == 5 and "Unpowered" in str(m["skipped"])
    for exc, code in ((cli.nzfetch.RateLimited("HTTP 429", retry_after="20"), 4),
                      (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        assert run(code, tent=exc)["error"].get("retry_after") == exc.retry_after
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
