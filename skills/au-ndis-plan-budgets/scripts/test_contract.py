#!/usr/bin/env python3
"""Run the repository audit and offline budget fixtures."""
from datetime import date
import json
from unittest.mock import patch
from pathlib import Path

import cli
from smoke_test import fixtures
from contract_test import audit_skill


def check_quarters_and_labels(files, page):
    for mode, lines in files.items():
        index = page.replace(cli.LABELS["budget"], cli.LABELS[mode])
        raw = ("\n".join(lines).replace("SEP", "JUN") + "\n").encode()
        index = index.replace("</div>", f'<a href="/media/99/download?attachment">{cli.LABELS[mode]} '
                              f'June 2026 (CSV {len(raw)/1048576:.8f}MB)</a></div>')
        with patch.object(cli, "read", side_effect=[index.encode(), raw]) as get:
            doc = cli.lookup([mode, "--quarter", "“2026–q2”"])
            assert doc["results"] and doc["meta"]["latest_data"] == "2026-06-30"
            assert get.call_args.args[0] == cli.ROOT + "/media/99/download?attachment"
            assert "183 days" not in doc["meta"]["note"]
        for term in ("2026-Q5", "2026-Q1", "2027-Q1"):
            with patch.object(cli, "read", return_value=index.encode()):
                assert cli.lookup([mode, "--quarter", term])["error"]["code"] == 2
        data = ("\n".join([lines[0], '30SEP2026,"broken', lines[1].replace("SEP", "JUN"), *lines[1:]]) + "\n").encode()
        with patch.object(cli, "read", side_effect=[index.replace("6.7MB", f"{len(data)/1048576:.8f}MB").encode(), data]):
            args = (["--state", "NT", "--district", "Bārkly", "--age", "0–8", "--support", "Capital"]
                    if mode == "budget" else ["--state", "“NŚW”", "--district", "Sȳdney", "--disability", "Autism",
                                              "--age", "9–14", "--support", "Core"])
            doc = cli.lookup([mode, *args])
            assert doc["meta"]["partial"] and doc["meta"]["skipped_count"] == 2
            assert [e["line"] for e in doc["meta"]["first_skips"]] == [2, 3]
            assert doc["meta"]["first_skips"][1]["labels"] and doc["meta"]["first_skips"][0]["reason"]
            row, = doc["results"]
            if mode == "budget":
                assert row["age"] == "0 to 8" and row["suppressed"]
            else:
                assert row["state"] == "NSW" and row["utilisation_pct"] == 90
    with patch.object(cli, "read", side_effect=AssertionError):
        assert cli.lookup(["budget", "--state", "’"])["error"]["code"] == 2


def check_archives(files):
    filters = dict.fromkeys((*cli.DIMS, "support", "sil_or_sda"), "ALL")
    for day, stamp in [(date(2025, 6, 30), "30JUN2025"), (date(2025, 12, 31), "31DEC2025")]:
        lines = [r.replace("30SEP2026", stamp) for r in files["budget"]]
        lines.extend(f'{stamp},ALL,ALL,ALL,ALL,{support},"20,000.00",12000'
                     for support in ("CapacityBuilding", "Capital", "Core"))
        raw = ("\n".join(lines) + "\n").encode()
        rows, meta = cli.extract(raw, "budget", day, filters)
        assert len(rows) == 1 and not meta["partial"]
        for cut in (1, 2, 3):
            try:
                cli.extract(("\n".join(lines[:-cut]) + "\n").encode(), "budget", day, filters)
            except ValueError:
                continue
            raise AssertionError("Truncated four-row national trailer accepted")


def check_missing_class(files):
    filters = dict.fromkeys((*cli.DIMS, "support", "sil_or_sda"), "ALL")
    lines = [r.replace("30SEP2026", "31DEC2025") for r in files["utilisation"]]
    lines.append("31DEC2025,ALL,ALL,ALL,ALL,ALL,SuppClass_Missing,100%")
    raw = ("\n".join(lines) + "\n").encode()
    filters["support"] = "SuppClass_Missing"
    rows, meta = cli.extract(raw, "utilisation", date(2025, 12, 31), filters)
    assert len(rows) == 1 and rows[0]["utilisation_pct"] == 100 and not meta["partial"]


if __name__ == "__main__":
    page = ('<div class="field field-name-field-wysiwyg"><p>Data current as at:&nbsp;30 September 2026</p>'
            '<a href="/media/4611/download?attachment">Participant numbers and plan budgets data '
            'September 2026 (CSV 6.7MB)</a></div></html>')
    assert cli.release(page, "budget", date(2027, 5, 1))[0] == date(2026, 9, 30)
    for rel in ("next", "nofollow next"):
        paged = page.replace("</html>", f"<a rel = '{rel}' href='?page=2'>Next</a></html>")
        try:
            cli.release(paged, "budget", date(2027, 5, 1))
        except ValueError:
            pass
        else:
            raise AssertionError("Paged participant index accepted")
    assert cli.plain("Hawke’s Bay 2026–27") == cli.plain("Hawke's Bay 2026-27")
    assert cli.plain("Türkiye") == "turkiye" and not cli.plain(" ’ ")
    day = date(2026, 9, 30)
    link = cli.ROOT + "/media/4611/download?attachment"
    files = json.loads((Path(__file__).resolve().parents[1] / "tests/fixtures/source-sample.json").read_text())
    check_quarters_and_labels(files, page)
    check_missing_class(files)
    check_archives(files)
    for mode, lines in files.items():
        raw = ("\n".join(lines) + "\n").encode()
        for data, final in [((lines[0] + "\n").encode(), link), (raw, link.split("?")[0])]:
            with patch.object(cli, "release", return_value=(day, link, len(data))), \
                    patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(page.encode(), "", cli.PAGE), (data, "", final)]):
                assert cli.lookup([mode])["error"]["code"] == 6
    lines = files["budget"]
    data = ("\n".join([lines[0], "30SEP2026,error", *lines[1:]]) + "\n").encode()
    with patch.object(cli, "release", return_value=(day, link, len(data))), \
            patch.object(cli.nzfetch, "fetch_bytes", side_effect=[(page.encode(), "", cli.PAGE), (data, "", link)]):
        assert cli.lookup(["budget", "--district", "unknown"])["error"]["code"] == 6
    report = audit_skill(Path(__file__).resolve().parents[1])
    if report["ok"]:
        fixtures()
    print(json.dumps(report))
    raise SystemExit(0 if report["ok"] else 1)
