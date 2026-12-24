#!/usr/bin/env python3
"""Check visible times and index structure."""
from pathlib import Path
import json
import cli

SAMPLE = json.loads((Path(__file__).parents[1] / "tests/fixtures/source-sample.json").read_text())
EVENT = dict(SAMPLE["event"], eventStatus="https:" + "//schema.org/" + SAMPLE["event"]["eventStatus"])
DOC = (f'<html><link rel="canonical" href="{EVENT["url"]}"><h1>{EVENT["name"]}</h1>'
       f'<script type="application/ld+json">{json.dumps(EVENT)}</script>'
       + "".join(f'<div class="content-title"><h3>{k}</h3></div><div class="content-details">{v}</div>'
                 for k, v in SAMPLE["panels"].items()) + '</html>')
INDEX = f"""<urlset xmlns="urn:fixture">
<url><loc>{EVENT['url']}/</loc><lastmod>{SAMPLE['modified']}</lastmod></url>
<url><loc>{cli.PREFIX}rohtko/</loc><lastmod>2026-12-14T02:21:42+00:00</lastmod></url></urlset>"""


def check_fixture():
    pages = cli.index(INDEX)
    assert len(pages) == 2
    row = cli.detail(DOC, pages["wishful-thinking"])
    assert row["start_date"] == "2026-12-21" and row["access_icons"] == ["Wheelchair access"]
    assert row["sections"]["Dates & Times"][2:] == ["No screening Fri 25 Dec", "Doors 6pm", "Film 8pm"]
    assert row["sections"]["Tickets"] == ["$25"] and "$12.50" in row["sections"]["Ticket Notes"][0]


if __name__ == "__main__":
    check_fixture()
    print("[PASS] fixture")
    data = cli.lookup(["--search", "*"])
    if data.get("error", {}).get("code") in (4, 5):
        print("[SKIP] network error", data["error"]["message"])
    else:
        assert data["results"] and len(data["results"]) == data["meta"]["total_season_pages"], data.get("error")
        print("[PASS] live sitemap", len(data["results"]))
