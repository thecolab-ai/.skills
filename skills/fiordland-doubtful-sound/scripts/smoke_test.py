#!/usr/bin/env python3
"""Check source structure before making one live request."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli

SAMPLE = (Path(__file__).resolve().parents[1] / "tests/fixtures/day.html").read_text(encoding="utf-8")


NIGHT = (Path(__file__).resolve().parents[1] / "tests/fixtures/overnight.html").read_text(encoding="utf-8")
XML = ("<urlset>" + "".join(f"<url><loc>{cli.URL}{path}</loc><lastmod>2026-11-13T01:00:35+00:00</lastmod></url>"
                           for path in cli.PAGES.values()) + "</urlset>")


def invoke(topic):
    output = io.StringIO()
    with redirect_stdout(output):
        code = cli.main([topic, "--json"])
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"].startswith("https://www.realnz.com/") and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    with patch.object(cli, "fetch", return_value=SAMPLE) as fetch, patch.object(cli, "datetime", wraps=cli.datetime) as clock:
        from datetime import datetime, timezone
        clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
        assert invoke("unknown")[0] == 2 and not fetch.called
        fetch.side_effect = [XML, SAMPLE]
        code, data = invoke("day")
        assert not code and data["meta"]["paging_complete"] and "8pn" in data["meta"]["warning"]
        assert data["results"][0]["adult_from_nzd"] == "399"
        assert data["results"][0]["picnic_per_person_nzd"] == "39"
        fetch.side_effect = [XML, NIGHT]
        code, data = invoke("overnight")
        assert not code and data["results"][0]["adult_from_nzd"] == "799"
        assert "following day" in data["results"][0]["departure"]
        for broken in ("", SAMPLE[:-15], SAMPLE * 2, SAMPLE + '<a rel="next">', NIGHT,
                       SAMPLE.replace("$399", "$899", 1), SAMPLE.replace("$39 per", "$0 per", 1),
                       SAMPLE.replace("per adult", "per child"), SAMPLE.replace("before departure", "")):
            fetch.side_effect = [XML, broken]
            assert invoke("day")[0] == 6
        for missing in ("at 12.00pm", "returns 12.00pm", "12.00pm", "30 mins", "at least 10 years old",
                        "under 10", "0–23", "2–15", "One night", "two paying guests per cabin",
                        "adult fare must be added per child", "Infants do not count as paying guests.",
                        "A Single Occupancy Cabin", "two paying adult guests", "must be accompanied",
                        "One adult and one infant cannot", "Family Share Cabins:", "Not suitable for infants.",
                        "two guests per booking", "sole occupancy rate", "Private cabins:",
                        "Twin sleeping compartments:", "communal bathroom", "October", "No coach"):
            assert missing in NIGHT
            fetch.side_effect = [XML, NIGHT.replace(missing, "")]
            assert invoke("overnight")[0] == 6, missing
        row = data["results"][0]
        assert "sole occupancy rate" in row["private_cabins"]
        assert "communal bathroom" in row["twin_compartments"]
        assert "Not suitable for infants" in row["family_share"]
        assert "October" in row["coach_by_vessel"]["Fiordland Navigator"]
        assert "No coach" in row["coach_by_vessel"]["Milford Wanderer"]
        for missing in ("2.5 hour", "6 hours", "45 minutes", "30 minutes", "8pm"):
            assert missing in SAMPLE
            fetch.side_effect = [XML, SAMPLE.replace(missing, "")]
            assert invoke("day")[0] == 6, missing
        for bad in (XML.replace("2026", "2999"), "", XML * 2):
            fetch.side_effect = [bad]
            assert invoke("overnight")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4),
                              (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = [XML, exc]
            code, error = invoke("overnight")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: source shape, values and errors")
    code, data = invoke("overnight")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
        return 0
    if code:
        print(f"[FAIL] live: {data['error']['message']}")
        return code
    assert data["results"][0]["adult_from_nzd"] and data["results"][0]["cabin"]
    print("[PASS] live overnight cruise")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
