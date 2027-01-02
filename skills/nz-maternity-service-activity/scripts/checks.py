"""Fixture checks (offline) and live probes for nz-maternity-service-activity."""
import offline
from offline import as_text, broken, call

FILES = {name: (offline.FIXTURES / f"{name}.csv").read_bytes() for name in ("place", "birth_type", "carer")}
SEARCH, SEARCH_CARER = ((offline.FIXTURES / name).read_bytes() for name in ("search.html", "search_carer.html"))


def pages(change=lambda body: body, search=None):
    def fetch(url):
        if "/search/" in url:
            return search if search is not None else SEARCH_CARER if "primary+care" in url else SEARCH
        return change(FILES["place" if "Z01A" in url else "birth_type" if "VqJF" in url else "carer"])
    return fetch


def swap(old, new):
    def change(body):
        assert old in body, old
        return body.replace(old, new, 1)
    return pages(change)


def place():
    result = call("place", "--district", "canterbury", pages=pages())
    assert [(r["place_of_birth"], r["value"], r["denominator"], r["percent"]) for r in result["results"]] == [
        ("home", 341, 6273, 5.4), ("primary facility", 536, 6273, 8.5), ("secondary facility", 27, 6273, 0.4), ("tertiary facility", 5369, 6273, 85.6)]
    assert (result["results"][0]["percent_low"], result["results"][0]["percent_high"]) == (4.9, 6)
    meta = result["meta"]
    assert meta["latest_data"] == "calendar year 2024" and meta["released"] == "2025-12-18" and meta["edition_confirmed"]
    assert call("place", "--place", "home", pages=pages())["results"][0]["district_of_residence"] == "New Zealand"
    everyone = call("place", "--district", "all", "--place", "home", pages=pages())["results"]
    assert [r["district_of_residence"] for r in everyone] == ["Canterbury", "Wairarapa", "New Zealand"]
    assert "2024  Canterbury, home: 341 of 6,273 (5.4%)" in as_text("place", "--district", "Canterbury", pages=pages())


def no_row_is_not_zero():
    rows = call("place", "--district", "Wairarapa", "--place", "primary", "--year", "2023", pages=pages())["results"]
    assert rows[0]["value"] is None and "no row" in rows[0]["note"]
    assert "no figure" in as_text("place", "--district", "Wairarapa", "--place", "primary", "--year", "2023", pages=pages())
    dhb = call("carer", "--group", "Canterbury", pages=pages())["results"]
    assert [(r["carer"], r["value"]) for r in dhb] == [("lead maternity carer (LMC)", 6677), ("hospital district (DHB)", None), ("unknown", 15)]


def birth_types():
    rows = call("birth-type", "--district", "Canterbury", "--type", "caesarean", pages=pages())["results"]
    assert [(r["birth_type"], r.get("within"), r["value"], r["percent"]) for r in rows] == [
        ("caesarean section", None, 2236, 33.9), ("elective caesarean", "caesarean section", 867, 13.1), ("emergency caesarean", "caesarean section", 1369, 20.7)]
    assert len(call("birth-type", pages=pages())["results"]) == 14
    # Births of unknown type stand outside the denominator and have no percentage; that is not a fault.
    result = call("birth-type", "--district", "Unknown", "--type", "unknown", pages=pages())
    assert result["results"][0]["value"] > 0 and result["results"][0]["percent"] is None and "partial" not in result["meta"]


def carers():
    rows = call("carer", "--by", "ethnicity", "--group", "maori", pages=pages())["results"]
    assert [(r["ethnicity"], r["value"], r["percent"]) for r in rows] == [("Māori", 12443, 90.7), ("Māori", 329, 2.4), ("Māori", 944, 6.9)]
    assert "least deprived" in call("carer", "--by", "deprivation", "--group", "1", pages=pages())["meta"]["notes"][0]


def bad_input():
    for arguments in (("place", "--district", "Atlantis"), ("place", "--district", ""), ("place", "--place", "car"), ("birth-type", "--type", "breech"),
                      ("carer", "--by", "iwi"), ("carer", "--group", "Atlantis"), ("place", "--year", "2025"), ("place", "--year", "2024", "--to", "2024"),
                      ("hospital",)):
        assert call(*arguments, pages=pages(), expect=2)["error"]["type"] == "invalid_input"


def odd_row_is_left_out():
    line = b"2024,home,Canterbury,341,6273"
    odd = call("place", "--district", "Canterbury", pages=swap(line, b"2024,home,Canterbury,many,6273"))
    assert len(odd["results"]) == 3 and odd["meta"]["partial"] and odd["meta"]["skipped"]["count"] == 1
    odd = call("place", "--district", "Canterbury", pages=swap(line, b"2024,home,Canterbury,9341,6273"))
    assert len(odd["results"]) == 3 and odd["meta"]["partial"]
    cut = call("place", "--district", "Canterbury", "--place", "tertiary", pages=pages(lambda body: body + b"2024,home\n"))
    assert len(cut["results"]) == 1 and cut["meta"]["partial"]


def changed_source():
    assert call("place", pages=swap(b"Denominator", b"Base"), expect=6)
    assert call("place", pages=pages(lambda body: body.splitlines()[0] + b"\n"), expect=6)
    assert call("place", pages=pages(lambda body: b"<html>maintenance</html>"), expect=6)
    assert call("birth-type", pages=pages(lambda body: body.replace(b"all birth types", b"all")), expect=6)


def outages_and_editions():
    assert call("place", pages=broken(4), expect=4)["error"]["type"] == "blocked"
    assert call("place", pages=broken(5), expect=5)["error"]["type"] == "upstream_unavailable"
    result = call("carer", pages=pages(search=b"<html></html>"))
    assert result["results"] and result["meta"]["edition_confirmed"] is False


CHECKS = (place, no_row_is_not_zero, birth_types, carers, bad_input, odd_row_is_left_out, changed_source, outages_and_editions)


def _live_place(payload):
    assert [r["value"] for r in payload["results"]] == [341, 536, 27, 5369], payload["results"]


def _live_type(payload):
    total, *parts = [r["value"] for r in payload["results"]]
    assert total == sum(parts) > 15000


def _live_carer(payload):
    assert sum(r["value"] for r in payload["results"]) == payload["results"][0]["denominator"], payload["results"]


LIVE = ((("place", "--district", "Canterbury", "--year", "2024"), _live_place), (("birth-type", "--type", "caesarean"), _live_type),
        (("carer", "--by", "ethnicity", "--group", "Māori"), _live_carer))
