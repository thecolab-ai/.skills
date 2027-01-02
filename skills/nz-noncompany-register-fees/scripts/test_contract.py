#!/usr/bin/env python3
"""Check the fee pages without network access."""
import json

import kit
from cli import PAGES, main
from offline import ROOT, check_failures, invoke, saved
from contract_test import audit_skill

URL = {name: url for name, (url, _) in PAGES.items()}
LIVE = {URL[n]: saved(f"{n}.html") for n in ("incorporated-societies", "limited-partnerships", "retirement-villages")}


def ask(*args, expected=0, replies=LIVE, **kw):
    return invoke(main, args, replies, expected, **kw)


def edited(name, old, new):
    page = LIVE[URL[name]]
    assert old.encode() in page, old
    return {**LIVE, URL[name]: page.replace(old.encode(), new.encode())}


def check_fixture():
    society = ask("fees", "incorporated-societies")
    assert [(r["total_excl_gst"], r["total_incl_gst"]) for r in society["results"][:2]] == [(88.89, 102.22), (177.78, 204.45)]
    assert [r["penalty"] for r in society["results"][2:]] == [25, 100] and society["results"][2]["total_incl_gst"] is None
    assert society["meta"]["latest_data"] == "2026-04-06" and "is able to charge" in society["meta"]["source_rules"][0]
    partner = ask("fees", "limited-partnerships")["results"]
    assert partner[0]["effective_from"] == "2022-07-01" and partner[0]["published"]["XRB levy excl GST"] == "$6"
    # "No fee" is a published answer. "N/A" is not zero.
    assert partner[2]["no_fee"] and partner[2]["total_incl_gst"] is None and partner[2]["published"]["Total incl GST"] == "No fee"
    village = ask("fees", "retirement-villages", "--service", "annual return")
    assert [r["total_incl_gst"] for r in village["results"]] == [400, 650, 1300]
    assert "exactly 34 or 85 units" in village["meta"]["warnings"][0]
    assert {r["section"] for r in ask("fees", "retirement-villages")["results"]} == {
        "Registering a new retirement village", "Filing an annual return", "Registering a change of circumstances", "Cancelling a registration"}
    none = ask("fees", "retirement-villages", "--service", "unicorn")
    assert none["results"] == [] and "Less than 34 units" in none["meta"]["note"]
    for bad in (("fees", "companies"), ("fees", "--service", ""), ("fees", "a", "b"), ()):
        ask(*bad, expected=2)
    # Three of six registers down: the rest are given and the missing ones named.
    down = {URL[n]: kit.nzfetch.FetchError("timed out") for n in ("building-societies", "credit-unions", "friendly-societies")}
    some = ask("fees", "--service", "annual return", replies={**LIVE, **down})
    assert some["meta"]["partial"] and len(some["results"]) == 4 and len(some["meta"]["registers_read"]) == 3
    assert sum(w.startswith("Register not read") for w in some["meta"]["warnings"]) == 3
    # An odd figure is left out and named. A changed heading or page stops the answer.
    odd = ask("fees", "incorporated-societies", replies=edited("incorporated-societies", "$204.45", "see below"))
    assert odd["meta"]["partial"] and "see below" in odd["meta"]["warnings"][0] and len(odd["results"]) == 3
    late = ask("fees", "incorporated-societies", replies=edited("incorporated-societies", "working days after", "days after"))
    assert late["meta"]["partial"] and "penalties" in late["meta"]["warnings"][0]
    broken = edited("incorporated-societies", "$100", "$100*")
    one = ask("fees", "incorporated-societies", "--service", "more than", replies=broken)
    assert one["meta"]["partial"] and "readable" in one["meta"]["note"] and not one["results"]
    mixed = {**LIVE, **down, URL["credit-unions"]: kit.nzfetch.Blocked("HTTP 403")}
    assert ask("fees", replies=mixed)["asked"][-1] == URL["credit-unions"]
    ask("fees", "retirement-villages", expected=6, replies=edited("retirement-villages", "incl GST", "today"))
    ask("fees", "retirement-villages", expected=6, replies={**LIVE, URL["retirement-villages"]: LIVE[URL["limited-partnerships"]]})
    assert "$102.22 incl GST" in ask("fees", "incorporated-societies", text=True)
    assert len(ask("registers")["results"]) == 6
    check_failures(main, ["fees", "incorporated-societies"], LIVE, URL["incorporated-societies"])


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixture()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
