#!/usr/bin/env python3
"""Offline AT mooring checks."""
from datetime import datetime
import json
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import audit_skill

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "tests/fixtures/listing.html").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 24)


def offline(*args, page=PAGE, final=cli.SOURCE_URL):
    reply = (page.encode(), "text/html", final)
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), patch.object(cli.nztime, "now", return_value=NOW):
        return cli.lookup(["search", *args, "--json"])


def fixtures():
    assert "31 days" in offline(page=PAGE.replace("22/12", "22/10"))["meta"]["note"]
    response = offline("--area", "bayswater")
    first, second = response["results"]
    assert response["meta"]["total_listed"] == 3 and response["meta"]["total"] == 2
    assert first["number"] == "BC049" and first["price"] == "$4,500 sale price only"
    assert first["licensed_for"] == "Length: 12m Type: keeler or launch"
    assert second["number"] == "BA020" and second["date_listed"] is None
    conflict, = offline("--number", "wo012")["results"]
    assert conflict["heading"] == "For rent" and conflict["price"] == "$5000 sale price only"
    assert response["meta"]["latest_data"] == "2026-12-22"
    alternate = PAGE.replace("Price", "Rent price", 1).replace("Mooring licensed for", "", 1)
    item = offline(page=alternate)["results"][0]
    assert item["price_label"] == "Rent price" and item["licensed_for"] is None


def check_ads():
    for value in ("0.4", "800mm", "1.8m deep at spring tide", "Not provided", ""):
        row = f"<tr><td>Chart datum</td><td>{value}</td></tr>"
        data = offline(page=PAGE.replace("</table>", row + "</table>", 1))
        assert data["results"][0]["chart_datum"] == (value or None)
        assert data["results"][1]["chart_datum"] is None
    for field in ("Date listed", "Price", "Mooring number"):
        bad = PAGE.replace(field, "Other", 1)
        data = offline(page=bad)
        meta = data["meta"]
        assert [r["number"] for r in data["results"]] == ["BA020", "WO012"]
        assert meta["total_listed"] == 3 and meta["total"] == 2
        assert meta["partial"] and not meta["paging_complete"] and meta["skipped_count"] == 1
        label = "Bayswater ad 1" + ("" if field == "Mooring number" else " (BC049)")
        assert meta["skipped_ads"] == [label] and label in meta["note"]
        assert offline("--number", "BC049", page=bad)["error"]["code"] == 6
    conflict = offline(page=PAGE.replace("BC049", "BA020"))
    assert [r["number"] for r in conflict["results"]] == ["WO012"]
    assert conflict["meta"]["skipped_count"] == 2 and "BA020" in conflict["meta"]["note"]
    # A bad price field must not make the other copy of the number unique.
    bad_duplicate = PAGE.replace("BC049", "BA020").replace("Price", "Other", 1)
    assert offline("--number", "BA020", page=bad_duplicate)["error"]["code"] == 6
    data = offline(page=bad_duplicate)
    assert [r["number"] for r in data["results"]] == ["WO012"]
    assert data["meta"]["skipped_count"] == 2


def hostile():
    assert offline("--number", "WO12")["error"]["code"] == 2
    assert offline("--area", "Atlantis")["error"]["code"] == 2
    assert offline("--area", "")["error"]["code"] == 2
    assert offline("--area", "\u0304")["error"]["code"] == 2
    assert offline(page=PAGE.replace("</html>", '<a href="?view=list&amp;page=2">More</a>' + "</html>"))["error"]["code"] == 6
    for bad in (PAGE[:-10], PAGE.replace("</table>", "", 1), PAGE.replace("Mooring number", "Other"),
                PAGE.replace("panel-accordion-", "changed-", 1), PAGE.replace("Price", "Other"),
                PAGE.replace("</at-accordion>", "Load more</at-accordion>"),
                PAGE.replace("22/12", "31/12"), "access denied"):
        result = offline(page=bad)
        assert not result["results"] and result["error"]["code"] == 6
    for exc, code in ((cli.nzfetch.RateLimited("429", retry_after="120"), 4),
                      (cli.nzfetch.Blocked("403"), 4), (cli.nzfetch.FetchError("timeout"), 5)):
        with patch.object(cli.nzfetch, "fetch_bytes", side_effect=exc):
            result = cli.lookup(["search"])
            assert result["error"]["code"] == code and not result["results"]
            assert result["error"].get("retry_after") == exc.retry_after


def check_empty():
    import io
    from contextlib import redirect_stdout

    empty = (ROOT / "tests/fixtures/empty.html").read_text(encoding="utf-8")
    reply = (empty.encode(), "text/html", cli.SOURCE_URL + "/")
    for flags in (["--json"], []):
        with redirect_stdout(io.StringIO()) as out, patch.object(cli.nzfetch, "fetch_bytes", return_value=reply), \
                patch.object(cli.nztime, "now", return_value=NOW):
            assert cli.main(["search"] + flags) == 0, out.getvalue()
        if flags:
            payload = json.loads(out.getvalue())
            assert payload["results"] == [] and payload["meta"]["source_url"]
        assert "No moorings listed" in out.getvalue()
    assert offline(page=empty, final=cli.SOURCE_URL.rsplit("/", 1)[0])["error"]["code"] == 6
    absent = offline("--area", "Atlantis", page=empty)
    assert absent["results"] == [] and "No moorings listed." in absent["meta"]["note"]
    panels = empty[empty.index("<at-accordion-section>"):empty.index("</at-accordion>")]
    mixed = PAGE.replace("</at-accordion>", panels + "</at-accordion>")
    assert offline(page=mixed)["meta"]["total_listed"] == 3
    for area in ("Akapoua Bay", "Beach Haven", "Buckleton Beach", "Picnic Bay", "Stanley Bay"):
        result = offline("--area", area, page=mixed)
        assert not result["results"] and area in result["meta"]["note"] and "error" not in result
    bay = offline("--area", "Buckleton Bay", page=mixed)
    assert bay["results"] == [] and "Buckleton Beach (Buckleton Bay)" in bay["meta"]["note"]
    without_alias = mixed.replace("in Buckleton Bay.", "in Buckleton Beach.")
    assert offline("--area", "Buckleton Bay", page=without_alias)["error"]["code"] == 2
    assert offline("--number", "WO12", page=mixed)["error"]["code"] == 2
    for variant in (empty.replace("in Buckleton Bay.", "in Buckleton Beach."),
                    empty.replace("in Akapoua Bay.", "in Akapoua Bay"),
                    empty.replace("<p>No listings</p>", "No listings")):
        assert offline(page=variant)["meta"]["total_listed"] == 0
    for bad in ("", empty.replace("in Akapoua Bay.", "in Another Bay."),
                empty.replace("<p>No listings", "<p hidden>No listings"),
                empty.replace("No listings", ""), empty.replace("No listings", "<script>No listings</script>"),
                empty.replace("No listings", "Unavailable"), empty.replace("</html>", "<a rel='next'></a></html>")):
        assert offline(page=bad)["error"]["code"] == 6


if __name__ == "__main__":
    check_empty()
    import cli
    assert cli.plain("Hawke’s  Bāy 2026–27") == cli.plain("Hawke's Bay 2026-27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    report = audit_skill(ROOT)
    fixtures()
    check_ads()
    hostile()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
