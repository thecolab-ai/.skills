#!/usr/bin/env python3
"""Offline contract and parser checks."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
import cli  # noqa: E402
from contract_test import audit_skill  # noqa: E402
from runtime import nzfetch  # noqa: E402
from smoke_test import check_fixture  # noqa: E402
from testkit import ask, call, check_failures, fixture  # noqa: E402


def check():
    check_fixture()
    page, dates = fixture("capacities.html"), fixture("sitemap.xml")

    def go(*args, text=page, site_map=dates, expected=0):
        return ask(args, {cli.PAGE: text, cli.SITEMAP: site_map}, expected)

    def names(answer):
        return [r["name"] for r in answer["results"]]

    everything = go("search")
    assert everything["meta"]["matched"] == 10 and not everything["meta"]["partial"] and everything["meta"]["unit"] == "people"
    assert everything["meta"]["latest_data"] == max(r["page_changed_at"] for r in everything["results"])
    assert names(go("search", "--location", "CENTRAL otago")) == ["Cloudy Bay", "Mt Difficulty", "The Finery"]
    assert names(go("search", "finery")) == ["The Finery"]
    # The site's venue pages can give other figures than its table, so every search says so, a fruitless one too.
    for words in ("finery", "zebra"):
        assert any("room list on a venue's own page" in n for n in go("search", words)["meta"]["notes"])
    assert names(go("search", "--min-dining", "450", "--sort", "dining")) == ["One New Zealand Stadium", "Awapuni Function Centre", "Fantail & Turtle"]
    # A layout printed as 0 is not a match, and is not hidden either.
    theatre = go("search", "--location", "Central Otago", "--min-theatre", "50")
    assert names(theatre) == ["The Finery"] and theatre["meta"]["no_figure_left_out"] == 2
    assert any("Cloudy Bay" in n and "no figure" in n for n in theatre["meta"]["notes"])
    both = go("search", "--min-theatre", "120", "--min-dining", "130", "--location", "Central Otago")
    assert names(both) == ["The Finery"] and both["meta"]["no_figure_left_out"] == 0
    first = go("search", "--limit", "2")
    assert first["meta"]["truncated"] and first["meta"]["matched"] == 10 and len(first["results"]) == 2
    # Nothing matching is a proper answer.
    none = go("search", "--min-dining", "90000")
    assert none["results"] == [] and none["meta"]["venues_read"] == 10 and not none["meta"]["partial"]
    assert go("search", "zebra")["results"] == []
    assert {"location": "Central Otago", "venues": 3} in go("locations")["results"]
    code, out, _, _ = call(["search", "ahu"], {cli.PAGE: page, cli.SITEMAP: dates}, as_json=False)
    assert code == 0 and "dining 80 | theatre no figure" in out and "1 space |" in out

    unknown = go("search", "--location", "Otago", expected=2)["error"]["message"]
    assert "Central Otago" in unknown and "Dunedin" not in unknown  # the labels come from the page
    for bad in (["--min-dining", "0"], ["--min-dining", "lots"], ["--min-seats", "5"], ["--location", ""], ["--sort", "price"], ["--limit", "0"], [""]):
        go("search", *bad, expected=2)

    # One odd row is skipped and named, and the rest are still given.
    for old, new in ((">800<", ">about 800<"), (">800<", "><"), (">800<", ">8,00<"), ('href="/palmerston-north-venue/awapuni"', "")):
        odd = page.replace(old, new, 1)
        assert odd != page
        answer = go("search", text=odd)
        assert answer["meta"]["matched"] == 9 and answer["meta"]["skipped_count"] == 1
        assert "Awapuni Function Centre" in answer["meta"]["skipped"][0]

    # The site map shows when the table has lost venues.
    rows = page.split('<tr class="css-collapse-item">')
    short = go("search", text='<tr class="css-collapse-item">'.join(rows[:4] + rows[5:]))
    assert short["meta"]["matched"] == 9 and "1 venues in the site map are not in the table" in short["meta"]["skipped"][0]
    # Without the site map the capacities still stand, with no dates and marked partial.
    refused = nzfetch.UnexpectedReply("HTTP 415")
    refused.status = 415
    for lost in (nzfetch.FetchError("timed out"), refused, dates[:-20], "<urlset></urlset>"):
        undated = go("search", "finery", site_map=lost)
        assert undated["results"][0]["dining"] == 130 and undated["results"][0]["page_changed_at"] is None
        assert undated["meta"]["partial"] and "page dates" in undated["meta"]["skipped"][0] and "latest_data" not in undated["meta"]
    odd_date = go("search", "finery", site_map=dates.replace("<lastmod>2026", "<lastmod>soon"))
    assert odd_date["results"][0]["page_changed_at"] is None

    for text in (page.replace("Dining</th>", "Seated</th>"), page.replace("capacity-index-table", "venues"),
                 page.replace("css-collapse-item", "x").replace("<td", "<div"), page[:-30]):
        go("search", text=text, expected=6)
    # The site's bot protection is a refusal, and is asked only once.
    stopped = go("search", text=refused, expected=4)
    assert "bot protection" in stopped["error"]["message"] and stopped["asked"] == [cli.PAGE]
    check_failures(["search"], {cli.PAGE: page, cli.SITEMAP: dates}, cli.PAGE)


if __name__ == "__main__":
    with patch.object(cli.time, "sleep"):
        check()
    result = audit_skill(Path(__file__).resolve().parents[1])
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["ok"] else 1)
