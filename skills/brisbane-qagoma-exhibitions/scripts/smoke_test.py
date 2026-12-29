#!/usr/bin/env python3
"""Check abbreviated listing cards and the live exhibition grid."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def run(*args):
    with redirect_stdout(io.StringIO()) as buf:
        code = cli.main([*args, "--json"])
    data = json.loads(buf.getvalue())
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def card(slug, title, dates, venue, admission):
    path = "/exhibition/" + slug
    return (f'<li class="card"><a href="{path}"></a><header class="card__header">'
            f'<h1 class="heading-md"><a href="{path}">{title}</a></h1></header><ul>'
            f'<li class="card__when"><span>When</span>{dates}</li>'
            f'<li class="card__where"><span>Where</span>{venue}</li>'
            f'<li class="card__admission"><span>Admission</span>{admission}</li></ul></li>')


def fixtures():
    sample = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    source = (card(*sample[0]) + '<h2 class="heading-lg">Current & Upcoming</h2><ul>'
              + "".join(card(*row) for row in sample) + "</ul></section></html>")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2027, 2, 3)

    with patch.object(cli, "datetime", Clock), patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert run("--venue", "Queensland")[0] == 2
        fetch.assert_not_called()
        fetch.return_value = (source.encode(), "text/html", cli.URL)
        code, data = run()
        assert not code and len(data["results"]) == data["meta"]["total"] == 3
        assert data["results"][0]["title"] == "Study One" and data["results"][2]["end_date"] is None
        code, data = run("--venue", "goma", "--search", "TWO")
        assert not code and data["meta"]["returned"] == 1
        assert data["results"][0]["start_date"] == "2027-04-12"
        assert run("--search", "unknown")[0] == 2
        for bad in ("", source[:-10], source.replace("2026", "2028").replace("12 Apr", "12 Dec"),
                    source.replace("</html>", '<a rel = "next" href="?page=2">More</a></html>'),
                    source.replace("card__admission", "changed"), source.replace("sample-b", "sample-c"),
                    source.replace("Free", "").replace("Buy Tickets", ""), source.replace("</html>", '<a rel="next"></html>')):
            fetch.return_value = (bad.encode(), "text/html", cli.URL)
            assert run()[0] == 6
        fetch.side_effect = cli.nzfetch.RateLimited("HTTP 429", retry_after="60")
        code, data = run()
        assert code == 4 and data["error"]["retry_after"] == "60"
        fetch.side_effect = cli.nzfetch.Blocked("HTTP 403")
        assert run()[0] == 4
        fetch.side_effect = cli.nzfetch.FetchError("timeout")
        assert run()[0] == 5


def main():
    fixtures()
    print("[PASS] fixture cards, dates, filters and failures")
    code, data = run("--venue", "GOMA")
    if code:
        skip = code in (4, 5)
        print("[SKIP]" if skip else "[FAIL]", data["error"]["message"])
        return 0 if skip else 1
    assert data["results"] and all(r["venue"] == "GOMA" for r in data["results"])
    print("[PASS] live GOMA exhibitions", data["meta"]["returned"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
