#!/usr/bin/env python3
"""Test destination and room lookups plus a live property."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli

FIXTURES = Path(__file__).resolve().parents[1] / "tests/fixtures"
SAMPLE = (FIXTURES / "wanaka.html").read_bytes()
CONFERENCE = (FIXTURES / "conference.html").read_bytes()
INDEX = """Bella Vista Accommodation Nationwide operates 1 motels across New Zealand
<a href="/our-motels/wanaka" data-category="Navigation" data-action="Header Link" data-name="Wānaka"> Wānaka</a>
</html>""".encode()


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z") and data["meta"]["source_url"]
    if code:
        assert data["error"]["code"] == code and not data["results"]
    return code, data


def check_fixture():
    def directory(body=INDEX):
        return body, {}, cli.INDEX

    def profile(body=SAMPLE):
        return body, {}, cli.INDEX + "/wanaka"

    with patch.object(cli.nzfetch, "fetch_bytes") as fetch:
        assert invoke("get")[0] == 2 and not fetch.called
        fetch.side_effect = [directory()]
        assert invoke("get", "unknown")[0] == 2
        fetch.side_effect = [directory()]
        assert invoke("list")[1]["results"][0]["destination"] == "Wānaka"
        fetch.side_effect = [directory(), profile()]
        code, data = invoke("get", "WANAKA")
        assert not code and data["meta"]["hours"]["Weekends"] == "9:00AM - 4:00PM"
        assert data["meta"]["updated_at"] is None and data["meta"]["total"] == 1
        assert data["results"][0]["floor_area"] == "16m²"
        assert data["results"][0]["bed_label"] == "1 x Queen Bed"
        combined = SAMPLE.replace(b"</section>", CONFERENCE + b"</section>")
        fetch.side_effect = [directory(), profile(combined)]
        code, data = invoke("get", "wanaka")
        assert not code and data["meta"]["total"] == data["meta"]["returned"] == 2
        assert data["results"][1] == dict(room="Conference Room", guest_label="30 people",
                                          bed_label=None, floor_area="95m²")
        for town, heading in [("Franz Josef Glacier", "Franz Josef Glacier"),
                              ("Greymouth", "Greymouth Bella vista"),
                              ("Hanmer Springs", "Hamner Springs Bella Vista")]:
            page = SAMPLE.decode().replace("/wanaka", "/" + cli.key(town)).replace("Wānaka Bella Vista", heading)
            assert cli.rooms(page, town)[1]["destination"] == town
        fetch.side_effect = [directory(), profile(combined.replace(b"30 people", b"unknown"))]
        code, data = invoke("get", "wanaka")
        assert not code and data["meta"]["partial"] and data["meta"]["skipped"] == ["Conference Room"]
        assert data["meta"]["total"] == 2 and data["meta"]["returned"] == len(data["results"]) == 1
        for bad in (b"", INDEX.replace(b"1 motels", b"2 motels"), INDEX+b'<a rel="next">'):
            fetch.side_effect = [directory(bad)]
            assert invoke("list")[0] == 6
        for marker in (b"/wanaka", b"Weekends", b"heading0", b"room_0", b"people", b"16m", b"1 x Queen Bed"):
            fetch.side_effect = [directory(), profile(SAMPLE.replace(marker, b""))]
            assert invoke("get", "Wānaka")[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = [directory(), exc]
            code, error = invoke("get", "wanaka")
            assert code == expected and error["error"].get("retry_after") == exc.retry_after


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture: directory, office hours, room labels and errors")
    code, data = invoke("get", "queenstown")
    if code in (4, 5):
        print(f"[SKIP] live: {data['error']['message']}")
    elif code:
        print(f"[FAIL] live: {data['error']['message']}")
        raise SystemExit(code)
    else:
        assert data["meta"]["address"] and data["results"]
        print("[PASS] live Queenstown reception and rooms")
