#!/usr/bin/env python3
"""Exercise both page layouts and the separate council closure notice."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli


def selwyn_page():
    sample = (Path(__file__).resolve().parents[1] / "tests/fixtures/selwyn.html").read_text(encoding="utf-8")
    panel = next(line for line in sample.splitlines() if line.startswith("<h4>"))
    panels = [panel.replace("Example", f"Town {n}") for n in range(8)] + [panel.replace("Example", "Rolleston")]
    return sample.replace(panel, "".join(panels))


def coromandel_page():
    parts = ["<html><h1>Dump Stations</h1><h4>Dump Stations</h4>",
             "<p>Council locations are free. Charges may apply elsewhere.</p>"]
    for area, count in cli.COUNTS.items():
        parts.append(f"<h5>{area}</h5><ul>")
        parts.extend(f"<li>Sample&nbsp;{n}</li>" for n in range(count))
        parts.append("</ul>")
    return "".join(parts) + "<p>*Charges may apply.</p></html>"


def invoke(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main([*args, "--json"])
    data = json.loads(out.getvalue())
    assert data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["error"]["code"] == code and not data["results"]
    else:
        assert data["meta"]["source_url"] == cli.SOURCES[args[0]][0]
        assert data["meta"]["source_date"] is None and data["meta"]["paging_complete"]
        assert data["meta"]["returned"] == len(data["results"]) > 0
    return code, data


def check_fixture():
    tc, sel = coromandel_page(), selwyn_page()
    with patch.object(cli.nzfetch, "fetch_text", return_value=tc) as fetch:
        assert invoke("unknown")[0] == 2 and not fetch.called
        assert invoke("selwyn", "--query", "  ")[0] == 2 and not fetch.called
        code, result = invoke("coromandel", "--query", "paUanui")
        assert not code and result["meta"]["total"] == 28 and len(result["results"]) == 2
        assert result["results"][0] == {"area": "Pāuanui", "listing": "Sample 0"}
        assert invoke("coromandel", "--query", "nowhere")[0] == 2
        fetch.return_value = sel
        code, result = invoke("selwyn", "--query", "rolleston")
        assert not code and result["meta"]["total"] == 9
        row, = result["results"]
        assert "Status: Open" in row["listing"] and "North side" in row["listing"]
        notes = " ".join(result["meta"]["notes"])
        assert "seven" in notes and "nine" in notes and "BP" in notes and "closed" in notes
        for district, page in (("selwyn", sel), ("coromandel", tc)):
            for bad in ("", page * 2, page[:-10], page.replace("<html>", '<html><a rel="next">')):
                fetch.return_value = bad
                assert invoke(district)[0] == 6
        for district, bad in (("selwyn", sel.replace("closed", "changed")), ("selwyn", sel.replace("Status:", "")),
                              ("selwyn", sel.replace("Town 0", "Town 1")), ("selwyn", sel.replace("seven", "eight")),
                              ("coromandel", tc.replace("<li>Sample&nbsp;0</li>", "", 1)),
                              ("coromandel", tc.replace("Council locations", "Other")),
                              ("coromandel", tc.replace("Tairua", "Another"))):
            fetch.return_value = bad
            assert invoke(district)[0] == 6
        for exc, expected in [(cli.nzfetch.RateLimited("HTTP 429", retry_after="45"), 4),
                              (cli.nzfetch.Blocked("challenge"), 4), (cli.nzfetch.FetchError("timeout"), 5)]:
            fetch.side_effect = exc
            code, data = invoke("selwyn")
            assert code == expected and data["error"].get("retry_after") == exc.retry_after


def main():
    check_fixture()
    print("[PASS] fixture: counts, separate closure, filters and failures")
    for district in cli.SOURCES:
        code, data = invoke(district)
        if code in (4, 5):
            print(f"[SKIP] live: {data['error']['message']}")
            continue
        if code:
            print(f"[FAIL] live: {data['error']['message']}")
            return code
        assert data["meta"]["total"] == len(data["results"])
        print(f"[PASS] live {district} listings and notes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
