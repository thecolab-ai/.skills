#!/usr/bin/env python3
"""Run the repository checks and the source fixtures without network access."""
from pathlib import Path
import sys

from smoke_test import check_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402

def check_empty():
    import cli
    import io
    import json
    from contextlib import redirect_stdout
    from unittest.mock import patch

    from smoke_test import FILES, invoke, reply

    page = (FILES / "events.html").read_text()
    blank = (FILES / "empty.html").read_text()
    url = cli.URL + "nt/"
    args = ["--state", "nt"]
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, \
                patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(blank, url)):
            assert cli.main(args + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No shows listed" in out.getvalue()
    for text in ("", "Maintenance", "<script>No Shows</script>", "<span hidden>No Shows</span>"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(blank.replace("No Shows", text), url)):
            assert invoke(*args)[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(blank, cli.URL)):
        assert invoke(*args)[0] == 6
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page.replace("Thursday", "Friday", 1))):
        assert invoke("--search", "missing")[0] == 6


def check_details():
    from contextlib import redirect_stdout
    import io
    from unittest.mock import patch
    import cli
    from smoke_test import FILES, invoke, reply

    page = (FILES / "events.html").read_text()
    detail = (FILES / "event.html").read_text()
    note = "Auslan access to the opening anthem and speeches."
    page = page.replace('<div class="event-list-grid-button">',
                        f'<p>{note} Other description.</p><div class="event-list-grid-button">', 1)
    page = page.replace(" &#8211; ", "—")
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page)):
        code, data = invoke()
        assert not code and not data["meta"]["partial"]
        first, second = data["results"]
        assert first["access_note"] == note and second["access_note"] is None
        assert second["end_date"] == "2027-01-01"
        assert invoke("--search", "Vīsion—Australia’s")[1]["results"] == [first]
    for link in ('<a href="?page=2" rel = "nofollow NEXT">2</a>', '<link rel=next href="?page=2">',
                 "<link href='/other' rel='canonical'>"):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page.replace("</head>", link + "</head>"))):
            assert invoke()[0] == 6
    timed = "Auslan access to the 2.30 pm session only."
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(page.replace(note, timed))):
        assert invoke()[1]["results"][0]["access_note"] == timed
    for failure, expected in ((cli.nzfetch.FetchError("503"), 5), (reply(detail, cli.URL), 6)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[reply(page), failure]):
            code, data = invoke("--event", first["event"])
            assert code == expected and data["meta"]["returned"] == len(data["results"]) == 0
    location = '<div class="ticketing-location"><h3>Location</h3><p>Hall<br />3 Main St<br>City, VIC</p></div>'
    for block, expected in ((location, "Hall, 3 Main St, City, VIC"), ("", None),
                            (location.replace("Hall", '<span class="hidden">Old Hall</span>Hall'), None),
                            (location.replace("<p>", "<p hidden>"), None)):
        records = [reply(page), reply(detail.replace("</body>", block + "</body>"), first["url"])]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=records):
            row, = invoke("--event", first["event"])[1]["results"]
            assert row["address"] == expected and row["time_label"] == "5:30 PM"
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[
            reply(page), reply(detail.replace("</body>", location + "</body>"), first["url"])]), \
            redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--event", first["event"]]) == 0
    assert note in out.getvalue() and "Hall, 3 Main St, City, VIC" in out.getvalue()
    broken = page.replace("event-list-grid-description-content", "other", 1)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(broken)):
        code, data = invoke()
        assert not code and data["results"] == [second] and data["meta"]["skipped_count"] == 1
        assert "Vision" in data["meta"]["skipped"][0]
    for bad in (page.replace('class="em-events-list"', 'class="em-events-list" hidden'),
                page.replace('<link rel=', '<link rel="canonical" href="other" /><link rel='),
                page.replace('<link rel=', '<!--<link rel=').replace('/></head>', '/>--></head>')):
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply(bad)):
            assert invoke()[0] == 6


if __name__ == "__main__":
    check_details()
    check_empty()
    import cli
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("TÜRKİYE") == "turkiye" and not cli.plain(" ’ ")
    check_fixture()
    raise SystemExit(run_contract_test(Path(__file__).resolve().parents[1]))
