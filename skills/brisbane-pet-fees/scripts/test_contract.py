#!/usr/bin/env python3
"""Check fee group boundaries, conditions and incomplete tables offline."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    sample = json.loads((ROOT / "tests/fixtures/source-sample.json").read_text())
    pages = {k: f'<link rel="canonical" href="{cli.URL[k]}">' + "".join(v) + "</html>"
             for k, v in sample.items()}

    def check(key, page=None, *args):
        with patch.object(cli, "fetch_text", return_value=pages[key] if page is None else page), \
                patch.object(cli, "datetime", wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 23, tzinfo=timezone.utc)
            return cli.lookup([key, *args])

    old = check("registration", pages["registration"].replace("2026-", "2024-"))
    assert "366 days" in " ".join(old["meta"]["conditions"])
    reg = check("registration")
    url = cli.URL["registration"]
    alternate = url + "/"
    for final, expected in ((alternate, 0), (url.rstrip("/") + "/other", 6)):
        reply = (pages["registration"].replace(url, alternate).encode(), "text/html", final)
        with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply):
            result = cli.lookup(["registration"])
        assert result.get("error", {}).get("code", 0) == expected, result

    assert reg["meta"]["latest_data"] == "2026-06-29T00:42:34Z"
    assert reg["meta"]["returned"] == 7 and not reg["meta"]["partial"]
    assert reg["results"][1]["amount_aud"] == "32.35" and "Wacol" in reg["results"][1]["note"]
    assert "50%" in " ".join(reg["meta"]["conditions"])
    imp = check("impound")
    assert imp["meta"]["returned"] == 10 and not imp["meta"]["partial"]
    assert [r["amount_aud"] for r in imp["results"] if r["group"] == "Cats"] == ["35.10", "53.30", "17.55"]
    assert "Eligibility unknown" in imp["meta"]["conditions"][-1]
    page = pages["impound"]
    row = next(r for r in re.findall("<tr>.*?</tr>", page) if "$68.85" in r)
    for replacement in ("", row * 2, row.replace("$68.85", ""), row.replace("$68.85", "<s>$68.85</s>"),
                        row.replace("<tr>", "<tr hidden>"), row.replace("$68.85", "$68.85 $88.50"),
                        row.replace("$68.85", '<span aria-hidden="true">$68.85</span>')):
        m = check("impound", page.replace(row, replacement))["meta"]
        assert m["returned"] == 9 and m["partial"] and "Dogs" in m["skipped"][0] and m["skipped_count"] == 1
    seized = next(r for r in re.findall("<tr>.*?</tr>", page) if "$130.70" in r)
    hidden = check("impound", page.replace(seized, "<!-- " + seized + " -->"))
    assert hidden["meta"]["partial"] and hidden["meta"]["returned"] == 9
    assert "Seized" in hidden["meta"]["skipped"][0] and "first day" in hidden["meta"]["skipped"][0]
    assert check("impound", page.replace("h3>", "h4>"))["results"] == imp["results"]
    assert check("impound", page.replace('</html>', '<a href="?page=2">Next</a></html>'))["error"]["code"] == 6
    more = f'<a href="{cli.URL["impound"]}?sort=name&amp;page=2">2</a>'
    assert check("impound", page.replace("</html>", more + "</html>"))["error"]["code"] == 6
    for bad in ("", page[:-10], page + "<!--", page + '<a rel = "alternate next">', page.replace("Cats", "Other"),
                page.replace("Animal/service", "Date"),
                page.replace("2026-", "2027-"), page.replace("not be", "be")):
        assert check("impound", bad)["error"]["code"] == 6
    p = pages["registration"]
    variant = p.replace("Non-desexed", "Non–desexed").replace("don’t", "don't").replace("Fees and", "Fēes and")
    normalised = check("registration", variant)
    assert normalised["meta"]["returned"] == 7 and not normalised["meta"]["partial"]
    assert normalised["results"][3]["fee"] == "Non–desexed dogs, first year"
    assert check("impound", page.replace(">Cats<", ">Cāts<"))["results"] == imp["results"]
    terms = [
        "Dog registrations are valid for 12 months and must be renewed each year.",
        "Regardless of when you pay, registration is valid from the original renewal.",
        "If you lose or damage your tag, replacement is free of charge for current registrations.",
        "If your dog passes away within 6 months, request a refund of 50% of the registration fee "
        "within 12 months of the renewal date.",
        "No, you don't need to register your cat in Brisbane. A permit applies for 4 or more cats.",
    ]
    extra = '<div id="terms" class="cmp-text">' + "".join(f"<p>{line}</p>" for line in terms) + "</div>"
    updated = check("registration", p.replace("</html>", extra + "</html>"))
    assert updated["meta"]["conditions"][-5:] == terms and updated["results"] == reg["results"]
    wrapped = extra.replace("fee within 12", "fee<br>within 12")
    assert terms[3] in check("registration", p.replace("</html>", wrapped + "</html>"))["meta"]["conditions"]
    for unsafe in (extra.replace("id=", "hidden id="), extra.replace("<p>", "<p hidden>")):
        assert check("registration", p.replace("</html>", unsafe + "</html>"))["meta"]["conditions"] == reg["meta"]["conditions"]
    for tag in ("small", "aside", "strong"):
        changed = p.replace("<p>", f"<{tag}>").replace("</p>", f"</{tag}>")
        reported = " ".join(check("registration", changed)["meta"]["conditions"])
        for phrase in ("50% discount", "Only applies to dogs from approved training service providers",
                       "don’t apply to regulated dogs"):
            assert phrase in reported, phrase
    assert check("registration", p.replace("approved training", ""))["error"]["code"] == 6
    assert check("registration", p.replace("data-tippy-content", "other"))["meta"]["returned"] == 6
    assert check("registration", p, "--page", "2")["error"]["code"] == 2
    assert cli.lookup(["unknown"])["error"]["code"] == 2
    for exc, code in ((cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.RateLimited("429", retry_after="25"), 4),
                      (cli.nzfetch.FetchError("unavailable"), 5)):
        with patch.object(cli, "fetch_text", side_effect=exc):
            assert cli.lookup(["registration"])["error"]["code"] == code


if __name__ == "__main__":
    result = audit_skill(ROOT)
    if result["ok"]:
        fixtures()
    print(json.dumps(result))
    raise SystemExit(0 if result["ok"] else 1)
