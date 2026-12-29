#!/usr/bin/env python3
"""Trimmed camping pages with synthetic rates and notices."""
from pathlib import Path
from contextlib import redirect_stdout
import io
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
PINE, POINT = [(SKILL / "tests/fixtures" / (slug + ".html")).read_text(encoding="utf-8") for slug in cli.CAMPS]


def query(*pages, args=()):
    with patch.object(cli, "fetch_page", side_effect=pages):
        return cli.run(["--json", *args])


def fixtures():
    data = query(PINE, POINT)
    pine, point = data["results"]
    assert data["meta"]["total"] == 2 and data["meta"]["retrieved_at"].endswith("Z")
    assert [r["source_url"] for r in data["results"]] == data["meta"]["source_urls"]
    assert pine["options"][0]["rates"][0]["price"] == "$30.00"
    assert pine["options"][1]["rates"][1]["price"] == "$6.00"
    assert "connection plug" in pine["options"][0]["conditions"]
    assert "on arrival" in pine["options"][1]["conditions"]
    assert "connection plug" not in pine["options"][1]["conditions"]
    assert point["options"][0]["conditions"].startswith("Unallocated")
    assert pine["kitchen"] == "Kitchen facilities are not included."
    assert "$5.00" in point["administration_fee"] and "8.00pm" in point["gate"]
    assert point["options"][0]["rates"][-1] == {"age_group": "Infants (0-4)", "price": "free"}
    selected = query(POINT, args=["--camp", "promenade-point"])
    assert selected["results"] == [point] and selected["meta"]["source_url"] == point["source_url"]


def details():
    pine = PINE.replace("plug.", 'plug. See <a href="uploads/images/TD%20Camp map.pdf">this map</a>.')
    pine = pine.replace("arrival.", 'arrival. See <a href="https://example.invalid/x.pdf">this map</a>.')
    pine = pine.replace("</article></html>", "<h2>Ice</h2><p>Limited ice.</p></article></html>")
    row, = query(pine, args=["--camp", "“Pīne–Beach”"])["results"]
    assert row["options"][0]["map_url"] == cli.BASE.split("campground")[0] + "uploads/images/TD%20Camp%20map.pdf"
    assert row["options"][1]["map_url"] is None and row["ice"] == "Limited ice."
    alternate = pine.replace('href="uploads/', 'href="/uploads/').replace(
        'Limited ice.</p>', 'Limited ice.</p><p>Bring your own.<br />No deliveries.</p>')
    alternate_row, = query(alternate, args=["--camp", "Pine Beach"])["results"]
    assert alternate_row["ice"] == "Limited ice. Bring your own. No deliveries."
    assert alternate_row["options"][0]["map_url"] == row["options"][0]["map_url"]
    assert query(POINT, args=["--camp", "Promenade Point"])["results"][0]["ice"] is None
    for price in ("$23.00", "$30.00", "free"):
        partial = query(pine.replace(price, ""), POINT)
        meta = partial["meta"]
        assert meta["partial"] and meta["skipped_count"] == pine.count(price)
        assert meta["skipped"][0]["campground"] == "Pine Beach"
        options = partial["results"][0]["options"]
        assert sum(len(o["rates"]) for o in options) == 6 - meta["skipped_count"]
        if price == "$30.00":
            assert options[1]["rates"][0]["price"] == "$23.00"
            assert meta["skipped"][0] == dict(campground="Pine Beach", type="Powered sites", age_group="Adults (15+)")
    with patch.object(cli, "fetch_page", return_value=pine.replace("$30.00", "TBC")), redirect_stdout(io.StringIO()) as out:
        assert cli.main(["--camp", "Pine Beach"]) == 0
    assert all(v in out.getvalue() for v in ("Limited ice.", "Skipped 1", "TD%20Camp%20map.pdf"))
    absent = POINT.replace("$18.00", "").replace("$7.00", "").replace("free", "")
    assert query(absent, args=["--camp", "Promenade Point"])["error"]["code"] == 6


def hostile():
    for body in ("", PINE[:-10], POINT, PINE.replace("15+", "18+"), PINE.replace("per night", "per day"),
                 PINE.replace("<p>Check the connection plug.</p>", ""), PINE.replace("<h2>Powered sites", "<h2>Other"),
                 PINE.replace("Powered sites", "Non-powered spaces"),
                 PINE.replace("Kitchen", "Cooking"),
                 PINE.replace("phone", "web"), PINE.replace("8.00pm", "TBC"),
                 PINE.replace("</html>", '<a REL = "nofollow NeXt" href="/more">2</a></html>'),
                 PINE.replace("</html>", '<a rel="next"></a></html>')):
        result = query(body, POINT)
        assert not result["results"] and result["error"]["code"] == 6
    assert query(args=["--camp", "unknown"])["error"]["code"] == 2
    assert query(cli.nzfetch.Blocked("block"))["error"]["code"] == 4
    for error, code in ((cli.nzfetch.FetchError("timeout"), 5), (cli.nzfetch.RateLimited("429"), 4),
                        (POINT.replace("5.00", ""), 6)):
        data = query(PINE, error)
        assert data["error"]["code"] == code and not data["results"]


def check_redirects():
    url, sample = cli.BASE + "pine-beach", PINE
    body = sample.encode()
    canonical = url[:-1] if url.endswith("/") else url + "/"
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", canonical)):
        assert cli.fetch_page(url) == sample
    with patch.object(cli.nzfetch, "fetch_bytes", return_value=(body, "text/html", url + "/archive")):
        try:
            cli.fetch_page(url)
        except ValueError as exc:
            assert "Redirect" in str(exc)
        else:
            raise AssertionError("Accepted a different source page")


if __name__ == "__main__":
    check_redirects()
    fixtures()
    details()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
