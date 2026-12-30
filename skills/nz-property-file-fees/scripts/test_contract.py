#!/usr/bin/env python3
"""Exercise all three layouts, date boundaries and failure paths offline."""
from contextlib import redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGES = {c: (ROOT / f"tests/fixtures/{c}.html").read_text(encoding="utf-8") for c in cli.SOURCES}


def run(council, *args, page=None, code=0, now=datetime(2026, 7, 1), failure=None, final=None):
    def reply(url, **kwargs):
        return (page or "").encode(), "text/html", final or url

    output = io.StringIO()
    with patch.object(cli, "datetime") as clock, redirect_stdout(output), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=failure or reply):
        clock.now.return_value = now
        assert cli.main([council, *args, "--json"]) == code
    data = json.loads(output.getvalue())
    assert data["meta"]["source_url"] and data["meta"]["retrieved_at"].endswith("Z")
    if code:
        assert data["results"] == [] and data["error"]["code"] == code
    return data


def checks():
    for name, date, amounts in (("tasman", "2026-07-01", ["50.00", "15.00", "30.00"]),
                                ("mackenzie", "2026/27", ["20.00", "25.00", "10.00"]),
                                ("tauranga", None, ["65.00"])):
        page = PAGES[name]
        data = run(name, page=page)
        meta = data["meta"]
        assert meta["paging_complete"] and meta["total"] == len(amounts)
        assert meta.get("latest_data") == date
        assert [row["amount_nzd"] for row in data["results"]] == amounts
        assert meta["source_url"] == cli.SOURCES[name][1] and meta["currency"] == "NZD"
        for bad in ("", page[:-10], page.replace("$", ""), page + '<a rel="next">',
                    page + '<a href="?page=2" rel="nofollow next">Next</a>', page + page,
                    page.replace("day", "month")):
            run(name, page=bad, code=6)
        if date:
            for day in (datetime(2026, 6, 30), datetime(2027, 7, 1)):
                run(name, page=page, now=day, code=6)
            run(name, page=page.replace("</table>", "", 1), code=6)
    assert "freshness unknown" in meta["conditions"][0] and "10 days" in meta["conditions"][2]
    t = PAGES["tasman"]
    notes = run("Tasman", page=t)["meta"]["conditions"]
    assert "9 working days" in notes[2] and "2-3 working days" in notes[3] and "unknown" in notes[4]
    conflict = run("“Tāsmān”", page=t.replace("$15", "$55", 1))
    assert conflict["meta"]["skipped"] == 1 and conflict["meta"]["skipped_items"] == ["Homeowners discount (per file)"]
    assert [r["amount_nzd"] for r in conflict["results"]] == ["50.00", "30.00"]
    with patch.object(cli, "lookup", return_value=conflict), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["tasman"]) == 0
    assert "Skipped | 1 | Homeowners discount" in out.getvalue() and "full schedule" not in out.getvalue()
    owner = t.replace("all requests", "all requests, including the property owner").replace(
        "Once proof", "Provide proof of payment by way of receipt or screenshot. Once proof")
    notes = run("tasman", page=owner.replace(" – ", " — "))["meta"]["conditions"]
    assert "owners" in notes[-2] and "screenshot" in notes[-1]
    run("tasman", page=t, final=cli.SOURCES["tasman"][1] + "?error", code=6)
    run("tasman", page=t.replace("backlogs", "other"), code=6)
    m = PAGES["mackenzie"]
    for council, source, item, amount in [
            ("mackenzie", m, "Flashcard (USB) – if requested", "$10.00"),
            ("tasman", t, "Homeowners discount (per file)", "$15.00")]:
        row = f"<tr><td>{item}</td><td>{amount}</td></tr>"
        for replacement in ("", row.replace(amount, f"<del>{amount}</del>"),
                            row.replace("<td>$", '<td style="text-decoration:line-through">$')):
            data = run(council, page=source.replace(row, replacement, 1))
            assert data["meta"]["skipped_items"] == [item] and len(data["results"]) == 2
    run("tauranga", page=PAGES["tauranga"].replace("$65.00", "<s>$65.00</s>"), code=6)
    assert "5-day" in run("mackenzie", page=m)["meta"]["conditions"][3]
    for old, new in [("Flashcard", "Other"), ("$10.00", "unknown"), ("<td>$10.00</td>", ""), ("$10.00</td>", "TBC")]:
        result = run("Mackenzie", page=m.replace(old, new).replace(" – ", " - "))
        assert result["meta"]["skipped_items"] == ["Flashcard (USB) – if requested"]
        assert len(result["results"]) == 2
    extra = "<tr><td>USB replacement</td><td>Call</td></tr>"
    result = run("mackenzie", page=m.replace("<tr><td>Flashcard", extra + "<tr><td>Flashcard"))
    assert result["meta"]["skipped_items"] == ["USB replacement"] and len(result["results"]) == 3
    assert "5–day" in run("mackenzie", page=m.replace("5-day", "5–day"))["meta"]["conditions"][3]
    assert "2—3" in run("tasman", page=t.replace("2-3", "2—3"))["meta"]["conditions"][3]
    request = ("Please put in writing Valuation number of property Physical address of property "
               "Proof of payment of our fee. After expiry a new request will have to be made. "
               "We can make arrangements for you to view the file online in one of our offices.")
    notes = run("mackenzie", page=m.replace("WeTransfer.", request + " WeTransfer."))["meta"]["conditions"]
    assert "required" in notes[-3] and "valuation number" in notes[-2] and "In-office" in notes[-1]
    extra = ("All associated cross-lease properties and unit title property information will be provided. "
             "Email contains a link to download your property file via secure FTP.")
    page = PAGES["tauranga"].replace("The link", extra + " The link")
    notes = run("tauranga", page=page)["meta"]["conditions"]
    assert "secure FTP" in notes[-2] and "cross-lease" in notes[-1]
    run("missing", code=2)
    run("tasman", "--page", "2", code=2)
    run("tasman", failure=cli.nzfetch.Blocked("403"), code=4)
    run("tasman", failure=cli.nzfetch.FetchError("timeout"), code=5)
    limited = cli.nzfetch.RateLimited("429", retry_after="15")
    assert run("tasman", failure=limited, code=4)["error"]["retry_after"] == "15"


if __name__ == "__main__":
    checks()
    report = audit_skill(ROOT)
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
