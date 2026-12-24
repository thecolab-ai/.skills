#!/usr/bin/env python3
"""Check all annual groups with invented prices and a live passenger lookup."""
import html
import io
import json
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import cli


def fixture():
    values = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    page = ("Registration renewal fees. For light trailers or caravans, you don’t have to pay the TAC charge "
            "or motor vehicle duty. For these you only have a 12-month registration option. "
            "With a concession you may be able to get a discount.")
    for kind, title in cli.GROUPS.items():
        if kind == "trailer":
            body = "<p>Annual registration fee: $" + values[kind][0] + "</p>"
        else:
            label = "passenger" if kind == "passenger" else "goods carrying"
            body = f"<p>Annual registration fee including TAC charge for {label} vehicles:</p><ul>"
            body += "".join(f"<li>{z}: ${v}</li>" for z, v in zip(cli.ZONES, values[kind])) + "</ul>"
        obj = {"text": {"repo:modifyDate": values["modified"], "xdm:text": body}}
        page += f'<h3>{title}</h3><div data-cmp-data-layer="{html.escape(json.dumps(obj))}">{body}</div>'
    return page + "</html>"


def exercise_fixtures():
    source = fixture()

    def run(code, kind="passenger", data=source, error=None):
        output = io.StringIO()
        with patch.object(cli, "datetime", wraps=datetime) as clock, \
                patch.object(cli.nzfetch, "fetch_text", return_value=data, side_effect=error), redirect_stdout(output):
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            assert cli.main([kind, "--json"]) == code, output.getvalue()
        result = json.loads(output.getvalue())
        assert result["meta"]["retrieved_at"].endswith("Z")
        if code:
            assert not result["results"] and result["error"]["code"] == code
        return result

    assert run(0)["results"][1]["annual_aud"] == "205.10"
    assert run(0, "goods")["results"][2]["annual_aud"] == "199.90"
    assert run(0, "trailer")["results"] == [dict(zone=None, annual_aud="33.70", tac_included=False)]
    run(2, "unknown")
    for bad in ("", source[:-10], source.replace("210.30", "100.00", 1), source.replace("2026", "2020"),
                source.replace("Metropolitan", "Other"), source.replace("210.30", "210.3"), source + source):
        run(6, data=bad)
    run(4, error=cli.nzfetch.Blocked("403"))
    run(5, error=cli.nzfetch.FetchError("timeout"))
    assert run(4, error=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]["retry_after"] == "15"


if __name__ == "__main__":
    exercise_fixtures()
    try:
        data = cli.lookup("passenger")
    except cli.nzfetch.FetchError as exc:
        print("[SKIP] network error", exc)
    else:
        print("[PASS] annual passenger", data["meta"]["total"], "risk zones")
