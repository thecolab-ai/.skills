#!/usr/bin/env python3
"""Offline checks on trimmed pages from © NZ On Air."""
from testkit import ask, contract, fixture, outages

import cli

LIST, RULES = fixture("recipients.html"), fixture("scheme.html")
RELEASES = fixture("releases.html").replace("</strong> of <strong>34", "</strong> of <strong>1")
STORY = cli.SITE + "/news/nz-games-sector-shows-continued-growth-as-new-gdsr-data-released/"
NEWS = {cli.RELEASES + "&p=1": RELEASES, STORY: fixture("release_2026.html")}


def studios() -> None:
    data = ask(LIST, "recipients")
    years = data["meta"]["years"]
    # 43 bullets, then 40 paragraphs and a blank one, then bullets under dollar bands.
    assert {y: f["recipients"] for y, f in years.items()} == {"2026": 43, "2025": 40, "2024": 33}
    assert data["meta"]["latest_data"] == "2026" and len(data["results"]) == 116 and not data["meta"]["partial"]
    assert years["2024"]["bands_with_nobody"] == ["$1.5m-$2m", "$2m-$2.5m"] and not years["2025"]["bands_published"]
    assert "two years after" in data["meta"]["disclosure"]
    rows = ask(LIST, "recipients", "--studio", "grinding gear")["results"]
    assert [(r["year"], r["band_nzd"]) for r in rows] == [(2026, None), (2025, None), (2024, "$2.5m-$3m")]
    assert ask(LIST, "recipients", "--studio", "weta", "--year", "2024")["results"][0]["band_nzd"] == "$750k-$1m"


def questions() -> None:
    ask(LIST, "recipients", "--year", "0", code=2)
    none = ask(LIST, "recipients", "--studio", "nintendo")
    assert none["results"] == [] and "No listed studio" in none["meta"]["note"]
    assert "2026, 2025, 2024" in ask(LIST, "recipients", "--year", "2019", code=2)["error"]["message"]
    ask(LIST, "recipients", "--studio", "--", code=2)


def rules_and_totals() -> None:
    data = ask(RULES, "scheme")
    assert any("20% refund" in r.get("text", "") for r in data["results"])
    dates = [(r["label"], r["at"]) for r in data["results"] if r["kind"] == "date"]
    assert dates == [("Registrations open", "2027-02-01T09:00:00+13:00"), ("Registrations close", "2027-02-26T16:00:00+13:00"),
                     ("Applications open", "2027-04-01T09:00:00+13:00"), ("Applications close", "2027-05-14T16:00:00+12:00")]
    assert data["meta"]["documents"][0]["url"].endswith("GDSR_Guidelines_v1.5.pdf")
    row, = ask(NEWS, "totals")["results"]
    assert row["published"] == "2026-07-08" and "$21.9m in rebates distributed to 43 studios" in row["statements"][0]
    assert not any("$829m" in s for s in row["statements"])  # studio revenue, not rebates


def odd_records() -> None:
    odd = LIST.replace("Ahwoo", "This studio has asked for its name to be shown only once a separate announcement has been made")
    data = ask(odd, "recipients")
    assert data["meta"]["skipped_count"] == 1 and len(data["results"]) == 115
    data = ask(LIST.replace("2025 GDSR recipients", "Last year's recipients"), "recipients")
    assert data["meta"]["partial"] and {r["year"] for r in data["results"]} == {2026, 2024}
    ask(LIST.replace("<details", "<section").replace("</details", "</section"), "recipients", code=6)
    broken = RULES.replace("<dd", "<span", 1).replace("</dd>", "</span>", 1)
    data = ask(broken, "scheme")
    assert data["meta"]["partial"] and not any("Registration" in r.get("round", "") for r in data["results"])
    late = ask(RULES.replace("Fri 14 May, 2027", "Mon 14 May, 2027"), "scheme")
    assert "Applications close" in late["meta"]["skipped"][0]
    ask({**NEWS, STORY: NEWS[STORY].replace("$", "")}, "totals", code=6)
    ask({**NEWS, cli.RELEASES + "&p=1": RELEASES.replace("GDSR", "Music")}, "totals", code=6)


if __name__ == "__main__":
    contract()
    studios()
    questions()
    rules_and_totals()
    odd_records()
    outages("recipients")
    outages("scheme")
    outages("totals")
    print("[PASS] recipients, bands, rules, dates, totals, odd records and outages")
