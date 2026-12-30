#!/usr/bin/env python3
"""Test a reduced price guide and failures without fetching."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
import re
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill
from smoke_test import SAMPLE, fixtures


def run(code, source=SAMPLE, args=("Sample",), local=False, today=datetime(2026, 12, 24), final=cli.URL):
    response = source if isinstance(source, Exception) else (source.encode(), "text/html", final)
    output = io.StringIO()
    with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]) as fetch:
        clock.now.return_value = today
        assert cli.main([*args, "--json"]) == code
        assert fetch.call_count == int(not local)
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["total"] == len(data["results"])
        assert data["meta"]["latest_data"] == "2026-12" and data["meta"]["paging_complete"]
    return data


def check():
    fixtures()
    extra = SAMPLE.replace('data-fuel="ev"', 'data-fuel="ev" data-body="suv" data-seats="5" '
                           'data-tow="1500" data-spare="full-size"').replace(">One</a>", ">CX–5</a>")
    car, = run(0, extra, args=("Sāmple", "--model", "CX5"))["results"]
    assert (car["body_style"], car["seats"], car["braked_towing_kg"], car["spare_tyre"]) == (
        "suv", "5", "1500", "full-size")
    van = run(0, extra)["results"][1]
    assert all(van[key] is None for key in ("body_style", "seats", "braked_towing_kg", "spare_tyre"))
    assert run(0, extra.replace('data-tow="1500"', 'data-tow=""'))["results"][0]["braked_towing_kg"] is None
    assert run(0, extra.replace('full-size', 'none'))["results"][0]["spare_tyre"] == "none"
    odd = extra.replace('data-tow="1500"', 'data-tow="0"').replace('full-size', '-')
    ev = run(0, odd)["results"][0]
    assert ev["braked_towing_kg"] == "0" and ev["spare_tyre"] is None
    clash = extra.replace('data-tow="1500"', 'data-tow="1500" data-tow="800"')
    assert run(0, clash)["results"][0]["braked_towing_kg"] is None
    warning = run(0, SAMPLE.replace("POA", ""))["meta"]["warning"]
    assert "Sample LWB" in warning and "NZA-80000" in warning
    broken = SAMPLE.replace('data-vid="NZA-80000"', "")
    data = run(0, broken)
    assert len(data["results"]) == 1 and data["meta"]["guide_total"] == 3
    assert "Skipped 1" in data["meta"]["warning"] and "Sample LWB" in data["meta"]["warning"]
    run(6, broken, args=("Sample", "--model", "LWB"))
    with patch.object(cli, "read", return_value=run(0, extra)), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["Sample"]) == 0
    assert "Body suv | seats 5 | braked towing (kg) 1500 | spare tyre full-size" in out.getvalue()
    assert len(run(0)["results"]) == 2
    data = run(0, args=(" samPle ", "--model", "onE"))
    assert data["meta"]["guide_total"] == 3 and data["meta"]["total"] == 1
    assert run(0, args=("Example",))["results"][0]["price_as_shown"] == "$50,450"
    for args in [(), (" ",), ("Sample", "--model", "")]:
        run(2, args=args, local=True)
    for args in [("Sam",), ("Sample", "--model", "Plus")]:
        run(2, args=args)
    old = run(0, today=datetime(2027, 1, 1))
    assert "Older edition" in old["meta"]["warning"]
    for old, new in [("December 2026", "January 2027"), ("3 models", "2 models"),
                     ("1 MODEL", "2 MODELS"), ("ALL BRANDS", "A – E"), ("WLTP", "NEDC"),
                     ("NZA-90000", "NZA-80000"), ("</html>", ""), ("kWh/100km", "miles"), ("L/100km", "mpg")]:
        assert old in SAMPLE
        run(6, SAMPLE.replace(old, new, 1))
    for old, new in [("<td>22</td>", ""),
                     ("<td>1.3", "<td>"), ("$38,111", ""), ("$34,123", "$34"), ("$34,123", "$39,123"),
                     ("POA", ""), ("phev", "ev"),
                     ('data-offer="1"', ''), ("nz-price__was", "new")]:
        assert old in SAMPLE
        assert "Skipped 1" in run(0, SAMPLE.replace(old, new, 1))["meta"]["warning"]
    run(6, SAMPLE.replace("$38,111", "", 1), args=("Unknown",))
    run(6, SAMPLE.replace("EV RANGE", "RANGE"))
    run(6, "")
    run(6, SAMPLE + '<a rel="next">Next</a>')
    run(6, SAMPLE + '<a href="?page=2" rel = "nofollow next">More</a>')
    run(6, SAMPLE.replace("</html>", '<span id="nz-prices-count">4 models</span></html>'))
    run(4, cli.nzfetch.Blocked("403"))
    run(5, cli.nzfetch.FetchError("timeout"))
    assert run(4, cli.nzfetch.RateLimited("429", retry_after="60"))["error"]["retry_after"] == "60"
    blank = re.sub("<tbody.*?</tbody>", "", SAMPLE, flags=re.S).replace("3 models", "0 models")
    empty = run(0, blank)
    assert empty["results"] == [] and empty["meta"]["guide_total"] == 0
    assert "No models listed" in empty["meta"]["warning"]
    run(6, blank.replace("0 models", "1 models"))
    run(6, blank.replace("</html>", '<span id="nz-prices-count">1 models</span></html>'))
    run(6, blank.replace("</table>", "unavailable</table>"))
    run(6, blank.replace("</table>", "</table>List unavailable"))
    run(6, blank.replace("</table>", "</table>Down for maintenance"))
    run(6, final=cli.URL.split("?")[0])
    run(6, final=cli.URL.replace("range=all", "range=a"))
    run(0, final=cli.URL.replace("/?", "?"))


if __name__ == "__main__":
    assert cli.plain("Hawke’s Bay – Café") == cli.plain("Hawkes Bay-Cafe")
    assert cli.plain("2026–27") == cli.plain("2026-27")
    assert not cli.plain(" ’ ")
    check()
    report = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
