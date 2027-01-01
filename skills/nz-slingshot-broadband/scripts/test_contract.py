#!/usr/bin/env python3
"""Check Slingshot plans and terms using trimmed monthly cards."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
F = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "tests/fixtures").glob("*.html")}


def run(service, *args, page=None, terms=None, code=0, total=2):
    responses = [F.get(service) if page is None else page]
    if service in ("wireless", "fibre"):
        responses.append(terms if terms is not None else F["terms" if service == "wireless" else "promo"])
    with patch.object(cli, "fetch_text", side_effect=responses) as fetch:
        data = cli.lookup([service, *args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    m = data["meta"]
    assert m["source_url"] == cli.BASE + ("" if code == 2 else cli.PAGES[service]) and m["retrieved_at"].endswith("Z")
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert data["results"] == []
    else:
        assert m["total"] == total and m["paging_complete"] and m["latest_data"] is None
        assert m["returned"] == len(data["results"]) == total - m["skipped_count"]
        assert m["partial"] == bool(m["skipped"])
    return data


def check_fixtures():
    for service, expected in (("dsl", 0), ("fibre", 6)):
        final = cli.BASE + cli.PAGES[service] + "/"
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=(F["dsl"].encode(), "text/html", final)):
            assert cli.lookup(["dsl"]).get("error", {}).get("code", 0) == expected
    fibre = run("fibre")
    first, second = fibre["results"]
    assert first["monthly_nzd"] == "101.25" and first["promotional_monthly_nzd"] == "91.25"
    assert first["from_price"] and "$6/month" in first["modem"] and "conflicts" in fibre["meta"]["terms"][-1]
    wireless = run("wireless")
    capped, unlimited = wireless["results"]
    assert "$150" in str(wireless["meta"]["terms"]) and "$99" not in str(wireless)
    assert capped["monthly_nzd"] == "60.25" and not unlimited["offer"] and not unlimited["cap_terms"]
    assert "$19" in capped["cap_terms"] and capped["data"].startswith("300GB")
    dsl, other = run("dsl")["results"]
    assert dsl["monthly_nzd"] == "94.25" and "Automatic" in dsl["cap_terms"]
    assert "VDSL" in dsl["speed"] and other["monthly_nzd"] == "109.25"
    for label, key in (("“Fībre–Broadband”", "fibre"), ("4G Wireless", "wireless"),
                       ("VDSL", "dsl"), ("ADSL", "dsl"), ("Copper", "dsl")):
        with patch.object(cli, "fetch_text", side_effect=[F[key], F["promo" if key == "fibre" else "terms"]]):
            assert cli.lookup([label])["meta"]["service"] == key
    faq = '<div id="standard-broadband-faq-accordion">'
    for field, info in (("collapse-standard-faq-3", "Allow seven days."),
                        ("collapse-faq-how-much-vdsl-naked", "Wiring incurs a fee.")):
        faq += f'<div id="{field}"><div class="acc-card_body"><p>{info}</p></div></div>'
    page = F["dsl"].replace("</html>", faq + "</div></html>")
    assert run("dsl", page=page)["meta"]["terms"][-2:] == ["Allow seven days.", "Wiring incurs a fee."]
    run("dsl", page=page.replace("collapse-standard-faq-3", "other"), code=6)
    page = F["wireless"].replace("</html>", "<li>Billing commences on activation</li></html>")
    extra = ("(b) An existing customer and are moving from a Fixed Broadband Plan to a Wireless Broadband Plan, "
             "after disconnection the Wireless Broadband Plan fee will be applied. Fixed Term "
             "If you have signed up to a fixed term Plan, downgrade costs $200 (Early Termination Charge).")
    terms = F["terms"].replace("</html>", extra + "</html>")
    notes = run("wireless", page=page, terms=terms)["meta"]["terms"]
    assert "Billing commences on activation" in notes and "after disconnection" in str(notes)
    assert "downgrade costs $200" in str(notes)
    styled = page.replace("<li>Billing commences", '<li class="billing"><strong>Billing</strong> commences')
    assert run("wireless", page=styled, terms=terms)["meta"]["terms"] == notes
    no_trigger = run("wireless", terms=terms)["meta"]["terms"]
    assert "after disconnection" in str(no_trigger)
    run("wireless", page=page, code=6)
    run("cable", code=2)
    run("dsl", "--page", "2", code=2)
    for service in ("wireless", "fibre"):
        source = F[service]
        good = run(service)["results"][1]
        bad = source.replace('href="#&frequency=Monthly"', 'href="#"', 1)
        data = run(service, page=bad)
        assert data["results"] == [good] and data["meta"]["skipped_count"] == 1
        first_card = source[source.index("<article "):source.index("</article>") + len("</article>")]
        extra_heading = first_card.replace(".25", ".75").replace(
            '<p class="plan-container__heading ', '<p class="plan-container__heading note">Offer</p>'
            '<p class="plan-container__heading ')
        for duplicate in (first_card, first_card.replace(".25", ".75"), extra_heading,
                          first_card.replace("Unlimited", "Unlīmited").replace(">300<", ">“300”<")):
            data = run(service, page=source.replace(first_card, first_card + duplicate), total=3)
            assert data["results"] == [good] and data["meta"]["skipped_count"] == 2
            assert all("duplicate" in name.lower() for name in data["meta"]["skipped"])
        run(service, page=source.replace("</article>", "", 1), code=6)
    for old in ("$91.25", "strikethrough", "$10 broadband", "/month</span>", "519/111"):
        data = run("fibre", page=F["fibre"].replace(old, "", 1))
        assert data["results"] == [second] and "Unlimited (" in data["meta"]["skipped"][0]
    assert run("dsl", page=F["dsl"].replace("Automatic", ""))["results"] == [other]
    for old in ("only available", "Modem rental", "12-Month"):
        run("fibre", terms=F["promo"].replace(old, ""), code=6)
    for old in ("2023", "$19", "inclusive of GST", "Fair Use Policy"):
        run("wireless", terms=F["terms"].replace(old, ""), code=6)
    page = F["wireless"]
    for bad in ("", page[:-10], page.replace("MBNZ", ""), page.replace("not eligible", "eligible"),
                page + '<link rel = "nofollow NEXT" href="?p=2">',
                page.replace("Mbps", "Kbps"), page + '<a rel="next">', F["dsl"]):
        run("wireless", page=bad, code=6)
    run("wireless", terms=cli.nzfetch.FetchError("timeout"), code=5)
    run("dsl", page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run("fibre", terms=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
