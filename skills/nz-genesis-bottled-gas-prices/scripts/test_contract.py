#!/usr/bin/env python3
"""Offline checks of refill, rental and fee readings, odd cells and failures."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib"))
from contract_test import run_contract_test  # noqa: E402
from offline import ROOT, ask, cli, network_errors, saved  # noqa: E402

PRICES, FEES = {cli.PRICES: saved("prices.html")}, {cli.FEES: saved("fees.html")}


def changed(replies, *pairs):
    """The same page with parts of its text replaced. Each part must be there."""
    (url, text), = replies.items()
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new)
    return {url: text}


def check():
    data = ask(PRICES, "prices")
    rental, refill, credit = data["results"]
    assert (rental["item"], rental["amount_nzd"], rental["per"]) == ("Monthly 2x 45kg gas bottle rental", 11.98, "month")
    assert (refill["item"], refill["amount_nzd"], refill["per"]) == ("45kg LPG gas bottle refill", 179.0, "bottle")
    assert refill["gst"] == "included" and "each bottle you order" in refill["conditions"][0]
    assert credit["kind"] == "conditional credit" and "minimum 2 bottle" in credit["conditions"][0]
    assert data["meta"]["latest_data"] == "2026-09-30" and "no start date" in str(data["meta"]["notes"])
    assert "$179.00 per bottle" in ask(PRICES, "prices", text=True)

    # The website prints "2026-09-30T09:00:00.12". Python 3.10 cannot parse that whole time.
    assert cli.edited({"properties": {"modified": "2026-09-30T09:00:00.1234567Z"}}) == "2026-09-30"

    # No offer today is normal. A missing rental or an unreadable price is a named gap.
    assert ask(changed(PRICES, ("$15 credit", "warm welcome")), "prices")["meta"]["total"] == 2
    gap = ask(changed(PRICES, ("$11.98", "TBC")), "prices")
    assert gap["meta"]["partial"] and "TBC" in gap["meta"]["skipped"][0] and gap["results"][0]["amount_nzd"] == 179.0
    assert "PARTIAL" in ask(changed(PRICES, ("$11.98", "TBC")), "prices", text=True)
    no_gst = ask(changed(PRICES, ("inclusive of GST", "shown")), "prices")
    assert no_gst["meta"]["partial"] and no_gst["results"][0]["gst"] == "not stated"
    ask(changed(PRICES, ("$179.00", "Call us")), "prices", code=6)
    ask(changed(PRICES, ("bottle refill*", "bottle*")), "prices", code=6)
    ask(changed(PRICES, ('"zones"', '"areas"')), "prices", code=6)
    ask(changed(PRICES, ("</script>", "")), "prices", code=6)

    data = ask(FEES, "fees")
    by_name = {r["item"]: r for r in data["results"]}
    urgent = by_name["Special/Urgent delivery - Mon-Fri, weekends & Stat. Hols"]
    assert urgent["amount_nzd"] == 230.0 and urgent["section"] == "LPG and Bottled Gas"
    assert "may not be possible" in urgent["conditions"][0]
    assert by_name["Lost or stolen cylinder"]["amount_nzd"] == 189.75
    assert by_name["New connections"]["amount_nzd"] is None and by_name["New connections"]["charge_printed"] == "Quoted"
    assert by_name["Card processing fee – applies to all credit or debit card payments"]["percent"] == 1.0
    # The gas table is read, not the electricity one, where this fee is $140.
    assert by_name["Meter site verification"]["amount_nzd"] == 180.0
    assert data["meta"]["latest_data"] == "2026-01-15" and "2026-12-17" in str(data["meta"]["notes"])
    assert "future" in str(ask(FEES, "fees", today="2026-01-02")["meta"]["notes"])
    assert ask(FEES, "fees", "--match", "bottled")["meta"]["total"] == 3
    none = ask(FEES, "fees", "--match", "helicopter")
    assert none["results"] == [] and "No fee matches" in str(none["meta"]["notes"])
    assert "No fees matched." in ask(FEES, "fees", "--match", "helicopter", text=True)
    ask(FEES, "fees", "--match", " ", code=2)
    ask(FEES, "prices", "--match", "x", code=2)
    undated = ask(changed(FEES, ("are effective 15 January 2026 and", "")), "fees")
    assert undated["meta"]["latest_data"] == "2026-12-17" and "no start date" in str(undated["meta"]["notes"])
    odd = ask(changed(FEES, ("$189.75", "from $189.75")), "fees")
    assert odd["meta"]["partial"] and "Lost or stolen cylinder: from $189.75" in odd["meta"]["skipped"]
    # A fee that is there but unreadable must not be reported as "No fee matches".
    lost = ask(changed(FEES, ("$189.75", "from $189.75")), "fees", "--match", "cylinder")["meta"]["notes"]
    assert "from $189.75" in str(lost) and "No fee matches" not in str(lost), lost
    ask(changed(FEES, ("Gas and LPG", "Other")), "fees", code=6)
    network_errors(PRICES, "prices")
    network_errors(FEES, "fees")


if __name__ == "__main__":
    check()
    raise SystemExit(run_contract_test(ROOT))
