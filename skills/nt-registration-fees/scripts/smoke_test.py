#!/usr/bin/env python3
"""Exercise the schedule with synthetic prices and check the published trailer table."""
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def fixture():
    values = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = f'<meta name="dcterms.modified" content="{values["modified"]}">'
    page += ("Fees include Motor Accidents Compensation. Number plate or NHV fee may also apply. "
             "Certificates can only be issued for vehicles with current registration. They may charge less. "
             "Customers pre-pay for a defect clearance inspection. For eligible plug-in electric vehicles.")
    for key, title, headers, count in cli.SECTIONS:
        page += f"<h3>{title}</h3>"
        if key == "light":
            size = "less than" if count == 5 else "greater than"
            page += f"<p>Some cylinders {size} 3000cc.</p>"
        page += "<table><tr>" + "".join(f"<th>{h}</th>" for h in headers) + "</tr>"
        for i in range(count):
            if key == "electric" and i == 0:
                name, rule = values["hybrid"]
                page += f'<tr><td>{name}</td><td colspan="4">{rule}</td></tr>'
                continue
            name = f"Row {i}"
            if key == "light" and count == 5:
                name = values["bands"][i]
            if key == "electric":
                name = values["plug_in"][i-1]
            prices = "".join(f"<td>{v}</td>" for v in values["prices"][:len(headers)-1])
            page += f"<tr><td>{name}</td>{prices}</tr>"
        page += "</table>"
    return page + "</html>"


def exercise_fixtures():
    source = fixture()

    def run(code, group="light", page=source, error=None):
        out = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, redirect_stdout(out), \
                patch.object(cli.nzfetch, "fetch_bytes", side_effect=error,
                             return_value=(page.encode(), "text/html", cli.SOURCE)):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main([group, "--json"]) == code, out.getvalue()
        data = json.loads(out.getvalue())
        if code:
            assert data["error"]["code"] == code and not data["results"]
        return data

    data = run(0)
    assert data["meta"]["total"] == 15 and data["meta"]["latest_data"] == "2026-11-04"
    assert data["results"][4]["group"] != data["results"][5]["group"]
    assert data["results"][0]["charges"]["6 months"] == "$560.90"
    assert "All periods" in run(0, "electric")["results"][0]["charges"]
    run(2, "unknown")
    assert run(0, "electric", source.replace('colspan="4"', 'colspan="2"'))["meta"]["skipped_count"] == 1
    for bad in ("", source[:-10], source.replace("6 months", "5 months"),
                source.replace("$305.00", ""), source + '<a rel="next">', source.replace("3000cc", "2000cc")):
        run(6, page=bad)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup("trailer")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        print("[PASS]", data["meta"]["total"], "trailer rows", data["meta"]["latest_data"])
