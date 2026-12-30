#!/usr/bin/env python3
"""Offline command and source contracts."""
import json
import sys
from pathlib import Path

from smoke_test import check_fixture, cli, invoke, XML, SAMPLE, NIGHT
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import audit_skill  # noqa: E402


def check_details():
    def faq(question, body):
        return (f'<div itemtype="https://schema.org/Question"><div itemprop="name">{question}</div>'
                f'<div itemprop="acceptedAnswer"><div itemprop="text">{body}</div></div></div>')

    parking = faq("Is there car parking at Mānāpouri?", "Free parking near the centre.")
    access = faq("What are the accessibility requirements for the Doubtful Sound Wilderness Cruise?",
                 "Board via steps. Please reach out for details.")
    day = SAMPLE.replace("8pn", "7pm the day before").replace("</html>", parking + access +
                         "<p>Manapouri is a short drive.</p><li>Due to floating wharf access use steps.</li></html>")
    with patch.object(cli, "fetch", side_effect=[XML, day]):
        code, data = invoke("day")
    row, = data["results"]
    assert code == 0 and "deadline unconfirmed" in data["meta"]["warning"]
    assert row["parking"].startswith("Free") and row["accessibility"] == "Board via steps."
    assert "short drive" in row["getting_there"] and "floating wharf" in row["mobility"]
    from contextlib import redirect_stdout
    from io import StringIO
    with patch.object(cli, "fetch", side_effect=[XML, SAMPLE]), redirect_stdout(StringIO()) as out:
        assert cli.main(["day"]) == 0
    assert "parking | unknown" in out.getvalue()
    extras = (faq("When is the picnic lunch provided?", "Day one only. Day two lunch is not included.")
              + faq("How much luggage can I take on my overnight cruise?", "One small bag.")
              + faq("Is the boat accessible for individuals with impaired mobility?", "Stairs between levels.")
              + "<li>Lunch on day two of two-night cruises</li><p>Accessibility: Floating wharves.</p>"
              + "<p>All our Doubtful Sound experiences start in Manapouri, at the centre.</p>")
    night = NIGHT.replace("</html>", extras + parking + "</html>").replace("Day-one", "Day–one")
    night = night.replace("2–15", "2 — 15").replace("0–23", "0‑23")
    night = night.replace("October - April", "October – April").replace("Twin-Share", "Twin–Share")
    with patch.object(cli, "fetch", side_effect=[XML, night]):
        code, data = invoke("overnight")
    row, = data["results"]
    assert code == 0 and "Inclusion uncertain" in data["meta"]["warning"]
    assert "Day one" in row["picnic_timing"] and "two-night" in row["second_day_lunch"]
    assert row["luggage"] == "One small bag." and "Stairs" in row["accessibility"]
    assert "wharves" in row["mobility"] and "centre" in row["getting_there"] and row["parking"]
    clarified = night.replace("Day two lunch is not included.", "For one-night cruises, lunch is not included.")
    with patch.object(cli, "fetch", side_effect=[XML, clarified]):
        assert "without specifying cruise length" not in invoke("overnight")[1]["meta"]["warning"]
    excluded = night.replace("Lunch on day two of two-night cruises", "Lunch on day two is not included")
    with patch.object(cli, "fetch", side_effect=[XML, excluded]):
        assert "Inclusion uncertain" not in invoke("overnight")[1]["meta"]["warning"]
    mixed = day.replace(parking, parking.replace("Free parking near the centre.", "") +
                        '<div itemtype="https://schema.org/Question"></div>')
    with patch.object(cli, "fetch", side_effect=[XML, mixed]):
        code, data = invoke("day")
    assert code == 0 and data["results"][0]["parking"] is None and data["meta"]["skipped"] == 2
    assert "Is there car parking" in data["meta"]["warning"] and "FAQ 3" in data["meta"]["skipped_names"]
    for broken in (NIGHT.replace("Coach connections available from", "No coach connections available from"),
                   NIGHT.replace("April only)</li>", "April only)</li><li>No coach connections available</li>")):
        with patch.object(cli, "fetch", side_effect=[XML, broken]):
            assert invoke("overnight")[0] == 6


if __name__ == "__main__":
    result = audit_skill(Path(__file__).resolve().parents[1])
    check_fixture()
    check_details()
    with patch.object(cli, "fetch", side_effect=[XML.replace("2026", "2024"), SAMPLE]):
        assert "over a year" in invoke("day")[1]["meta"]["warning"]
    hidden = SAMPLE.replace("<html>", "<html><template>").replace("</html>", "</template></html>")
    for page in (SAMPLE + '<link rel="alternate next" href="/2">', hidden):
        with patch.object(cli, "fetch", side_effect=[XML, page]):
            assert invoke("day")[0] == 6
    url = cli.URL + cli.PAGES["day"]
    for index, final, code in ((cli.INDEX, url.rstrip("/"), 0), (cli.URL, url, 6),
                               (cli.INDEX, cli.URL + cli.PAGES["overnight"], 6)):
        replies = [(XML.encode(), "application/xml", index), (SAMPLE.encode(), "text/html", final)]
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=replies):
            assert invoke("day")[0] == code
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
