#!/usr/bin/env python3
"""Offline checks of the list, the notice layouts, odd dates, contact details and errors."""
import json
from pathlib import Path

import cli
import customs
from contract_test import audit_skill
from fake_pdf import pdf
from fake_site import ask, check_failures, read

API = f"{customs.SITE}/api/listing/items?category=ae20844aae4f42deb4031b59592c0610&pageNumber=1&pageSize=100&sortAscending=true&sortBy=Recent"
LISTED, NOTICES = json.loads(read("list.json")), json.loads(read("notices.json"))
ADDRESS = {word: customs.SITE + next(r["url"] for r in LISTED["results"] if word in r["url"].casefold())
           for word in ("lacoste", "skellerup", "viacom", "cognac", "beiersdorf", "bridgestone", "ford", "acme")}
SITE = {cli.LIST: read("page.html"), API: read("list.json"),
        **{ADDRESS[name]: pdf([*NOTICES[name][:-1], NOTICES[name][-1] + NOTICES["contacts"]]) for name in ADDRESS}}


def listed(rows: list) -> dict:
    return {**SITE, API: json.dumps({**LISTED, "totalResults": len(rows), "results": rows}).encode()}


def notice(name: str, **site) -> tuple[dict, dict]:
    data = ask("read", ADDRESS[name], site={**SITE, **site})
    assert "Example" not in json.dumps(data) and "invalid" not in json.dumps(data), "contact details came through"
    return data["results"][0], data["meta"]


def check_fixtures() -> int:
    data = ask("search", "lacoste", site=SITE)
    row, = data["results"]
    assert row["kind"] == "trade mark" and row["url"] == ADDRESS["lacoste"] and data["meta"]["published_items"] == 9
    kinds = {r["title"]: r["kind"] for r in ask("search", site=SITE)["results"]}
    assert kinds["Bureau National Interprofessionnel du Cognac"] == "geographical indication" and kinds["Beiersdorf AG ©"] == "copyright"
    assert len(ask("search", "--kind", "copyright", site=SITE)["results"]) == 4
    assert {r["published"] for r in ask("search", "--since", "2026-12-22", "--until", "2026-12-22", site=SITE)["results"]} == {"2026-12-22"}
    assert ask("search", "--limit", "1", site=SITE)["meta"]["truncated"]
    none = ask("search", "gucci", site=SITE)
    assert none["results"] == [] and any("does not mean the goods are genuine" in n for n in none["meta"]["notes"])
    odd = ask("search", "--kind", "copyright", site=listed([{**LISTED["results"][0], "title": "Someone", "description": None}, {**LISTED["results"][0], "id": 2, "url": None}]))
    assert odd["results"] == [] and odd["meta"]["partial"] and odd["meta"]["skipped"] == 1 and "Someone" in odd["meta"]["notes"][1]
    ask("search", site=listed([]), code=6)
    # An apostrophe or full stops in the holder's name do not hide it.
    apostrophe = listed([{**LISTED["results"][0], "title": "L'Oreal S.A. ™", "description": None}])
    assert ask("search", "loreal", "sa", site=apostrophe)["meta"]["total"] == 1 == ask("search", "l'oreal", site=apostrophe)["meta"]["total"]

    row, meta = notice("lacoste")
    word, image = row["entries"]
    assert row["holder"] == "Lacoste" and row["notice_accepted_printed"] == "29 January 2009" and not meta["partial"]
    assert (word["number"], word["name"], word["type"]) == ("145236", "LACOSTE", "Word")
    assert (word["accepted"], word["last_reaccepted"], word["expires"]) == ("2009-01-29", "2022-12-14", "2027-12-15")
    assert word["classes"][0].startswith("Class 3 Perfumery") and word["classes"][0].endswith("preparations and deodorants.")
    assert image["type"] == "Image" and image["name"] is None and image["last_reaccepted"] == "2024-12-16" and any("only as a picture" in n for n in meta["notes"])

    # Goods that start a line with "mobile phones" or "fax machines" are not contact details, and the marks after them still come back.
    goods = [[text for line in page for text in ([line, "mobile phones, fax machines and", "facsimile machines; business address books;"]
             if line.startswith("Class 3") else [line])] for page in NOTICES["lacoste"]]
    assert goods != NOTICES["lacoste"]
    row, meta = notice("lacoste", **{ADDRESS["lacoste"]: pdf([*goods[:-1], goods[-1] + NOTICES["contacts"]])})
    assert [e["number"] for e in row["entries"]] == [word["number"], image["number"]] and not meta["partial"]
    assert "mobile phones" in row["entries"][0]["classes"][0]
    # Contact details in the middle are left out, and an expiry date that finds no entry is said.
    both = notice("lacoste", **{ADDRESS["lacoste"]: pdf([*NOTICES["lacoste"], NOTICES["contacts"], *NOTICES["ford"]])})[0]
    assert [e["number"] for e in both["entries"]][:2] == [word["number"], image["number"]] and both["entries"][-1]["name"] == "FORD"
    lost = notice("lacoste", **{ADDRESS["lacoste"]: pdf([*NOTICES["lacoste"], ["Date Expires 1 May 2030"]])})[1]
    assert lost["partial"] and any("could not be placed" in n for n in lost["notes"])

    row, meta = notice("skellerup")
    work, = row["entries"]
    assert work["works"] == ["SKELLERUP 4X4 MARATHON/POWER"] and work["last_reaccepted"] == "2025-05-16" and work["expires"] == "2030-05-18"
    assert len(notice("beiersdorf")[0]["entries"]) == 2
    row, _ = notice("cognac")
    assert row["holder"].endswith("Cedex, France") and row["entries"][0]["name"] == "Cognac" and row["entries"][0]["type"] == "Spirits"
    row, meta = notice("viacom")
    assert [e["expires"] for e in row["entries"]] == ["2031-02-03", "2030-02-03"] and meta["partial"]
    assert row["entries"][0]["accepted"] is None and row["entries"][1]["text"].startswith("(Unauthorised")
    # Dates as the notices really print them: slashes, one already past, and one that cannot be right.
    row, _ = notice("ford")
    assert row["entries"][0]["expires"] == "2028-07-18" and row["entries"][0]["name"] == "FORD"
    row, meta = notice("bridgestone")
    assert row["entries"][0]["expiry_date_passed"] and any("still lists the notice: 185528" in n for n in meta["notes"])
    row, meta = notice("acme")
    assert row["entries"][0]["last_reaccepted"] == "2029-03-04" and any("misprint: 1131399" in n for n in meta["notes"])
    # An expiry date that cannot be read is null and named, and the other entry still comes back.
    pages = [[line.replace("15 December 2027", "to be advised") for line in page] for page in NOTICES["lacoste"]]
    row, meta = notice("lacoste", **{ADDRESS["lacoste"]: pdf(pages)})
    assert row["entries"][0]["expires"] is None and row["entries"][1]["expires"] and meta["partial"] and any(n.endswith("null: 145236.") for n in meta["notes"])
    row, meta = notice("skellerup", **{ADDRESS["skellerup"]: pdf([*NOTICES["skellerup"], [], NOTICES["contacts"]])})
    assert meta["partial"] and any("Page(s) 2 are pictures" in n for n in meta["notes"])
    # The contacts are still left out if their heading goes.
    notice("lacoste", **{ADDRESS["lacoste"]: pdf([*NOTICES["lacoste"], NOTICES["contacts"][1:]])})

    for body in (b"%PDF-1.4 broken", b"<html></html>", pdf([[]]), pdf([["Trade Mark Notices"]])):
        ask("read", ADDRESS["ford"], site={**SITE, ADDRESS["ford"]: body}, code=6)
    for args in (("read", customs.SITE + "/media/abc/other.pdf"), ("read", "https://example.invalid/media/a/b.pdf"), ("read", "lacoste"),
                 ("search", "&&"), ("search", "--kind", "patent"), ("search", "--limit", "0"),
                 ("search", "--since", "2026-12-02", "--until", "2026-12-01"), ()):
        ask(*args, site=SITE, code=2)
    return sum(check_failures(*args, site=SITE, url=url) for args, url in (
        (("search",), cli.LIST), (("search",), API), (("read", ADDRESS["ford"]), ADDRESS["ford"])))


if __name__ == "__main__":
    report = audit_skill(Path(__file__).resolve().parents[1])
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
