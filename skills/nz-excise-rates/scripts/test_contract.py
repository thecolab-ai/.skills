#!/usr/bin/env python3
"""Offline checks of finding the right notice, the rate tables, units, dates and errors."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
import customs
from contract_test import audit_skill
from fake_site import ask, check_failures, read

API = f"{customs.SITE}/api/news/items?parentId=21341&pageNumber=1&pageSize=100&sortAscending=true&sortBy=Recent"
LISTED = json.loads(read("notices.json"))
YEAR = {n: f"{cli.ARCHIVE}/important-notices-archive-{n}" for n in range(2019, 2028)}
UPDATE = YEAR[2025] + "/update-on-excise-duty-and-levy-rates-for-alcohol-from-1-july-2025"


def address(word: str) -> str:
    return customs.SITE + next(r["url"] for r in LISTED["results"] if word in r["url"])


TOBACCO, ALCOHOL, LEVY = address("tobacco-products"), address("new-excise-duty-rates-for-alcohol"), address("alcohol-levy")
SITE = {cli.NOTICES: read("notices.html"), API: read("notices.json"), YEAR[2025]: read("archive.html"),
        TOBACCO: read("tobacco.html"), ALCOHOL: read("alcohol.html"), LEVY: read("levy.html"), UPDATE: read("alcohol2025.html")}
GONE = customs.nzfetch.UnexpectedReply("HTTP 404")
GONE.status = 404


def listed(rows: list) -> bytes:
    return json.dumps({**LISTED, "totalResults": len(rows), "results": rows}).encode()


def archive_of(year: int, *links: str) -> bytes:
    """An archive page with only these notices on it."""
    text = SITE[YEAR[2025]].decode()
    first, last = text.index(f'<a href="{YEAR[2025].removeprefix(customs.SITE)}/'), text.rindex("</a>") + 4
    body = "".join(f'<a href="{YEAR[year].removeprefix(customs.SITE)}/{link}"><span>{link.replace("-", " ")}</span></a>' for link in links)
    return (text[:first] + body + text[last:]).replace("Important notices - 2025", f"Important notices - {year}").encode()


def on(day: str):
    return patch.object(customs, "nz_now", lambda: customs.datetime.fromisoformat(day).replace(tzinfo=customs.NZ))


def check_now() -> None:
    data = ask("tobacco", site=SITE)
    rows, meta = data["results"], data["meta"]
    packet = next(r for r in rows if "not exceeding in weight 0.8 kg" in r["applies_to"])
    assert packet["applies_to"].startswith("Manufactured cigarettes: ") and [r["printed"] for r in packet["rates"]] == ["$1,309.71 per 1,000 cigarettes", "$1,358.33 per 1,000 cigarettes"]
    assert packet["rates"][1] == {"heading": "Rate of excise and excise-equivalent duty from 1 January 2027 (excl. GST)", "starts": "2027-01-01", "ends": None,
                                  "printed": "$1,358.33 per 1,000 cigarettes", "amount": "1358.33", "money_unit": "dollars", "per": "1,000 cigarettes"}
    assert len(rows) == 8 and meta["source_url"] == TOBACCO and meta["latest_data"] == "2026-12-03" and meta["rates_start"] == "2027-01-01"
    assert "not in force yet" in meta["notes"][0] and any("after midnight on 1 January 2027" in n for n in meta["notes"]) and not meta["partial"]
    data = ask("alcohol", site=SITE)
    low, beer = data["results"][:2]
    assert low["rates"][1]["money_unit"] == "cents" and low["rates"][1]["per"] == "litre of beverage" and low["rates"][0]["ends"] == "2026-06-30"
    assert beer["rates"][1]["amount"] == "38.999" and beer["rates"][1]["per"] == "litre of alcohol" and data["meta"]["notes"] == []
    data = ask("alcohol-levy", site=SITE)
    assert data["results"][1]["rates"][1]["printed"] == "$2.6570 cents per litre" and data["results"][1]["rates"][1]["money_unit"].startswith("unclear")
    assert any("dollar sign and the word cents" in n for n in data["meta"]["notes"]) and any("whether these rates include GST" in n for n in data["meta"]["notes"])


def check_years() -> None:
    old = ask("alcohol", "--year", "2025", site=SITE)
    assert old["meta"]["source_url"] == UPDATE and old["results"][1]["rates"][1]["printed"] == "$37.836 per litre of alcohol"
    levy = ask("alcohol-levy", "--year", "2025", site=SITE)
    assert levy["meta"]["source_url"] == UPDATE and levy["results"][0]["rates"][1]["printed"] == "0.7890 cents per litre"
    # 2023 printed no strengths, and a second table for one excise item.
    slug = "new-excise-duty-rates-for-alcohol-from-1-july-2023"
    past = ask("alcohol", "--year", "2023", site={**SITE, YEAR[2023]: archive_of(2023, slug), f"{YEAR[2023]}/{slug}": read("alcohol2023.html")})
    assert len(past["results"]) == 10 and all(r["applies_to"] is None for r in past["results"]) and any("Do not guess" in n for n in past["meta"]["notes"])
    assert past["results"][-1]["text_above"] == "Rates for excise item 99.44" and past["results"][0]["text_above"] != past["results"][-1]["text_above"]
    # A levy notice's second table does not say levy. It must not be taken for excise duty.
    notice = cli.read_notice
    with patch.object(customs, "fetch", lambda *_a, **_k: read("levy2019.html")):
        item = {"title": "", "url": YEAR[2019] + "/new-health-promotion-levy-on-alcohol", "published": None}
        assert notice(item, "alcohol")["rows"] == [] and len(notice(item, "alcohol-levy")["rows"]) == 33
    # In January the page restarts: the newest notices are then in the archive just closed.
    slug = "new-excise-duty-rates-for-alcohol-from-1-july-2026"
    fresh = {**SITE, API: listed([]), YEAR[2027]: GONE, YEAR[2026]: archive_of(2026, slug), f"{YEAR[2026]}/{slug}": SITE[ALCOHOL]}
    with on("2027-01-08"):
        assert ask("alcohol", site=fresh)["meta"]["source_url"].endswith("archive-2026/" + slug)
        ask("alcohol", site={**fresh, YEAR[2026]: GONE, YEAR[2025]: customs.nzfetch.FetchError("timed out")}, code=5)
    with on("2027-01-08"):
        assert not any("not in force" in n for n in ask("tobacco", site={**SITE, YEAR[2027]: GONE})["meta"]["notes"])
    # No current notice and no archive yet. A previous annual table is not proof of today's rate.
    with on("2027-01-08"):
        stale = ask("alcohol", site={**fresh, YEAR[2026]: GONE})
        assert stale["meta"]["partial"] and "not confirmed" in str(stale["meta"]["notes"])
    with on("2026-06-26"):
        upcoming = ask("alcohol-levy", site=SITE)
        assert "not in force yet" in upcoming["meta"]["notes"][0]
        assert "headed as current" not in upcoming["meta"]["notes"][0]
    with on("2026-09-27"):
        bad = {**SITE, API: json.dumps({**LISTED, "error": "failed"}).encode()}
        ask("alcohol", site=bad, code=6)
        no_ids = listed([{**r, "id": None} for r in LISTED["results"]])
        assert ask("alcohol", site={**SITE, API: no_ids})["meta"]["source_url"] == ALCOHOL
    with on("2026-12-30"):
        missing = ask("tobacco", "--year", "2025", site={**SITE, YEAR[2025]: archive_of(2025, "steel-levy"), YEAR[2024]: archive_of(2024, "steel-levy")}, code=2)
        assert "no tobacco rates starting in 2025" in missing["error"]["message"]
        ask("tobacco", "--year", "2029", site=SITE, code=2)


def check_odd() -> None:
    def tobacco(old: str, new: str) -> dict:
        text = SITE[TOBACCO].decode()
        assert old in text, old
        return ask("tobacco", site={**SITE, TOBACCO: text.replace(old, new).encode()})

    gap = tobacco("$1,697.86 per KTC", "to be confirmed")
    assert gap["meta"]["partial"] and gap["results"][0]["rates"][1]["amount"] is None and gap["results"][0]["rates"][1]["printed"] == "to be confirmed"
    two = tobacco("$290.34 per kilogram", "$290.34 per kilogram $1.00 per pouch")
    assert two["meta"]["partial"] and any("$1.00 per pouch" in n for n in two["meta"]["notes"])
    # A notice with no table is mentioned and the next one is used.
    first = {**LISTED["results"][0], "id": 1, "title": "Reduction in duty on heated tobacco", "url": "/about-us/news/important-notices/heated-tobacco"}
    plain = SITE[TOBACCO].decode()
    plain = plain[:plain.index("<table")] + plain[plain.rindex("</table>") + 8:]
    both = ask("tobacco", site={**SITE, API: listed([first, *LISTED["results"]]), cli.NOTICES + "/heated-tobacco": plain.encode()})
    assert both["meta"]["source_url"] == TOBACCO and any("Reduction in duty on heated tobacco" in n for n in both["meta"]["notes"])


def check_fixtures() -> int:
    with on("2026-12-30"):
        check_now()
        check_years()
        check_odd()
    for args in (("fuel",), ("alcohol", "--year", "2019"), ("alcohol", "--year", "next"), ("alcohol", "beer"), ()):
        ask(*args, site=SITE, code=2)
    return sum(check_failures(*args, site=SITE, url=url) for args, url in (
        (("tobacco",), cli.NOTICES), (("tobacco",), API), (("tobacco",), TOBACCO), (("alcohol", "--year", "2025"), YEAR[2025])))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
