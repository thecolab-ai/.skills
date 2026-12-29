#!/usr/bin/env python3
"""Check plan fields and unavailable states without network access."""
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/cards.html").read_text(encoding="utf-8")


def run(*args, page=PAGE, code=0):
    with patch.object(cli.nzfetch, "fetch_text", side_effect=[page]) as fetch:
        data = cli.lookup([*args, "--json"])
    assert data.get("error", {}).get("code", 0) == code, data
    assert data["meta"]["source_url"] == cli.URL and data["meta"]["retrieved_at"].endswith("Z")
    if code == 2:
        fetch.assert_not_called()
    if code:
        assert data["results"] == []
    return data


def check_fixtures():
    data = run()
    meta = data["meta"]
    capped, phone = data["results"]
    assert meta["total"] == meta["returned"] == 2 and meta["paging_complete"] and not meta["partial"]
    assert meta["latest_data"] is None and "12 months" in meta["modem_return"]
    assert capped["monthly_nzd"] == "89" and capped["anytime_data"] == "50GB" and not capped["phone"]
    assert capped["cap_overage_nzd_per_gb"] == "5.00" and capped["calling"] is None
    assert phone["monthly_nzd"] == "115" and phone["postage_nzd"] == "15" and phone["term_months"] == 24
    assert phone["cap_overage_nzd_per_gb"] is None and "local calling" in phone["calling"]
    assert run("--phone", "yes")["results"] == [phone]
    assert run("--phone", "no")["results"] == [capped]
    run("--phone", "maybe", code=2)
    run("--page", "2", code=2)
    for label in ("plan-head", "plan-item-inner", "plan-item"):
        updated = PAGE.replace(f'class="{label}', f'class="active {label}', 1)
        assert run(page=updated)["results"] == [capped, phone]
    assert run(page=PAGE.replace('class="plan-head"', 'class="plan-head active"', 1))["results"] == [capped, phone]
    for line in PAGE.splitlines():
        if line.startswith(("<li>Plan prices", "<li>Modem must", "<li>Fair usage")):
            for wrapper in ("<!-- {} -->", "<del>{}</del>", '<div hidden>{}</div>', '<s>{}</s>'):
                run(page=PAGE.replace(line, wrapper.format(line)), code=6)
    run(page=PAGE.replace("<ul>", "<ul hidden>"), code=6)
    run(page=PAGE.replace('class="tcb-notes', 'style="display:none" class="tcb-notes'), code=6)
    for replacement in ("", "-$89", "<s>$89</s>", "$89 $94", "$89 / week", "<span hidden>$89</span>"):
        page = PAGE.replace("$89", replacement)
        kept = run(page=page)
        assert kept["results"] == [phone] and kept["meta"]["partial"]
        assert kept["meta"]["skipped"] == [capped["plan"]] and kept["meta"]["skipped_count"] == 1
        run("--phone", "no", page=page, code=6)
    for field in ("policy applies", "Free national", "Unlimited anytime", "Phone</h3>"):
        assert run(page=PAGE.replace(field, ""))["results"] == [capped]
    start = PAGE.index('<div class="plan-item ')
    end = PAGE.index('<div class="plan-item ', start + 1)
    first = PAGE[start:end]
    changed = first.replace("plan-item", "plan-option")
    for variant in (changed, changed.replace("#RBIWirelessTerms", "#new-terms"),
                    first.replace("plan-item ", "plan-option ")):
        kept = run(page=PAGE.replace(first, variant))
        assert kept["results"] == [phone] and kept["meta"]["partial"]
        assert kept["meta"]["total"] == 2 and kept["meta"]["skipped"] == [capped["plan"]]
    link_only = changed.replace("RBI Wireless Broadband 50GB", "Regional plan")
    kept = run(page=PAGE.replace(first, link_only))
    assert kept["results"] == [phone] and kept["meta"]["skipped_count"] == 1
    assert kept["meta"]["partial"] and kept["meta"]["total"] == 2
    for wrapper in ("<!-- {} -->", "<div hidden>{}</div>", '<template>{}</template>',
                    "<section style='display: none'>{}</section>", '<div aria-hidden="true">{}</div>'):
        kept = run(page=PAGE.replace(first, wrapper.format(first)))
        assert kept["results"] == [phone] and kept["meta"]["partial"]
        assert kept["meta"]["skipped"] == [capped["plan"]]
    quoted = first.replace('"plan-item-inner"', "'plan-item-inner'").replace(
        '"plan-item card-colour-green col-xl-4 col-lg-6 col-md-6 col-12"', "'plan-item other'")
    assert run(page=PAGE.replace(first, quoted))["results"] == [capped, phone]
    dup = run(page=PAGE[:start] + PAGE[start:end] + PAGE[start:])
    assert dup["results"] == [phone] and dup["meta"]["skipped_count"] == 2
    for bad in ("", PAGE[:-10], PAGE.replace("$5.00", ""), PAGE.replace("24 Months", "12 Months"),
                PAGE.replace("RBI Wireless Broadband Plans", ""), PAGE + '<a rel="next">',
                PAGE + "<link href='?p=2' rel=next>", PAGE + '<a href="?p=2"><span>Next</span></a>'):
        run(page=bad, code=6)
    run(page=cli.nzfetch.FetchError("timeout"), code=5)
    run(page=cli.nzfetch.Blocked("challenge"), code=4)
    limited = cli.nzfetch.RateLimited("HTTP 429", retry_after="120")
    assert run(page=limited, code=4)["error"]["retry_after"] == "120"


if __name__ == "__main__":
    report = audit_skill(ROOT)
    check_fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
