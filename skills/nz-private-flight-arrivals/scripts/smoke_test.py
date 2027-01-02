#!/usr/bin/env python3
"""Fixture checks for the published airport list, then a bounded live check."""
from harness import call, failures, fixture, live, offline, text

PAGE = fixture("page.html")


def check_offline():
    wrapped = PAGE.replace(b"<li>Dunedin Airport</li>", b"<li><p>Dunedin Airport</p></li>")
    with offline({"": wrapped}):
        rows = call("airports")[1]["results"]
        assert [r["airport"] for r in rows[-2:]] == ["Dunedin Airport", "Hamilton Airport"]
    with offline({"": PAGE.replace(b"</main>", b'<a href="?page=2" rel="next">Next</a></main>')}):
        assert call("airports")[0] == 6
    with offline({"": PAGE}) as asked:
        code, data = call("airports")
        names = [r["airport"] for r in data["results"]]
        assert code == 0 and len(names) == 6 and names[0] == "Auckland International Airport" and names[-1] == "Hamilton Airport"
        assert all(r["status"] == ["Customs Place", "Place of First Arrival (MPI)"] for r in data["results"])
        assert data["meta"]["latest_data"] == "2025-07-18T09:54+12:00" and "first obtain permission" in data["meta"]["other_airports"]
        assert data["meta"]["links"][0]["url"].endswith("/places-of-first-arrival-airports/")
        for name in ("Dunedin", "dunedin airport", "DUD", "NZDN"):
            assert [r["airport"] for r in call("find", name)[1]["results"]] == ["Dunedin Airport"], name
        code, data = call("find", "Tauranga")
        assert code == 0 and data["results"] == [] and "not thereby closed" in data["meta"]["note"]
        assert "first obtain permission" in text("find", "Tauranga")
        asked.clear()
        for bad in ("airport", " ", "international", "x"):
            assert call("find", "--", bad)[0] == 2 and not asked, bad
    with offline({"": PAGE.replace(b"<li>Hamilton Airport</li>", b"<li>To be confirmed</li>")}):
        code, data = call("airports")
        assert code == 0 and len(data["results"]) == 5 and data["meta"]["partial"] and data["meta"]["skipped"] == ["To be confirmed"]
    with offline({"": PAGE.replace(b"18 July 2025", b"18 July 2021")}):
        assert "more than two years ago" in text("airports")
    for broken in (PAGE.replace(b"both Customs Places", b"all Customs Places"), PAGE.replace(b"<li>", b"<b>").replace(b"</li>", b"</b>"),
                   PAGE.replace(b"Page updated", b"Seen"), PAGE.replace(b"not on this list", b"elsewhere"), PAGE[:2000]):
        with offline({"": broken}):
            assert call("airports")[0] == 6
    failures("airports")


def listed(data):
    assert len(data["results"]) >= 4 and any("Auckland" in r["airport"] for r in data["results"])


def main():
    check_offline()
    print("[PASS] fixtures: list, lookup, unlisted airport, odd entry, old page and failures")
    return live([("published list", ("airports",), listed)])


if __name__ == "__main__":
    raise SystemExit(main())
