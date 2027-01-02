#!/usr/bin/env python3
"""Offline checks against trimmed real index pages and letters. People's names in the letters are replaced."""
from __future__ import annotations

import io
import json
import sys
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
import cli  # noqa: E402
import letters  # noqa: E402
from contract_test import run_contract_test  # noqa: E402
from frame import Fail, Reply  # noqa: E402
from pdf_text import read_pdf  # noqa: E402

INDEXES = json.loads((SKILL / "tests/fixtures/indexes.json").read_text(encoding="utf-8"))
LETTERS = json.loads((SKILL / "tests/fixtures/letters.json").read_text(encoding="utf-8"))
WHEN = "2026-12-30T00:00:00Z"


def pages(name: str) -> list[dict]:
    return [{**p, "rows": [{"x": x, "y": y, "size": size, "text": text, "hidden": hidden or None, "way": 0}
                           for x, y, size, text, hidden in p["rows"]]} for p in LETTERS[name]]


def ask(*argv: str, letter: str = "wellington_2027", body: bytes = b"%PDF-1.7", indexes: dict = INDEXES) -> tuple[int, dict]:
    def fake(url, hosts, **_):
        sector = next((s for s, page in cli.SECTORS.items() if page == url), None)
        if not sector:
            return Reply(body, url, WHEN)
        if isinstance(indexes[sector], Fail):
            raise indexes[sector]
        return Reply(indexes[sector].encode(), url, WHEN)

    out, err = io.StringIO(), io.StringIO()
    with patch.object(cli, "get", side_effect=fake), patch.object(letters, "read_pdf", return_value=pages(letter)), \
            redirect_stdout(out), redirect_stderr(err):
        code = cli.main([*argv, "--json"])
    assert not err.getvalue(), err.getvalue()
    return code, json.loads(out.getvalue())


def index() -> None:
    code, data = ask("list")
    assert code == 0 and len(data["results"]) == 11 and data["meta"]["partial"] is False
    # The page puts November 2026 above December 2026: dates decide the order.
    assert [d["date_in_title"] for d in data["results"][:2]] == ["2026-12-21", "2026-11-18"]
    assert data["meta"]["latest_data"] == "2026-12-21" and not any(d["title"].endswith(".pdf") for d in data["results"])
    _, data = ask("list", "--company", "Wellington Electricity")
    assert [(d["date_in_title"], d["applies_to"]) for d in data["results"]] == [("2026-12-21", "named in title"), ("2020-03-31", "several companies")]
    _, data = ask("list", "--company", "Zzz Power")
    assert data["meta"]["company_named"] is False and all(d["applies_to"] == "several companies" for d in data["results"])
    code, data = ask("list", "--about", "submarine")
    assert code == 0 and data["results"] == [] and data["meta"]["partial"] is False
    code, data = ask("list", "--year", "2026", "--sector", "airports")
    assert [d["date_in_title"] for d in data["results"]] == ["2026-05-08"]


def letter() -> None:
    code, data = ask("decision", "Wellington Electricity 2027")
    row, = data["results"]
    assert code == 0 and row["letter_date"] == "2026-12-21" and row["heading"].startswith("Conditional exemption relating to")
    assert row["heading"].endswith("Determination 2012") and data["meta"]["source_url"] == row["url"]
    # Two runs of numbers: the letter, then its appendix.
    assert [p["paragraph"] for p in row["passages"]] == ["1", "2", "3", "4", "5", "1", "2", "3", "4", "5"]
    grant = row["passages"][8]
    assert grant["section"] == "Conditional exemption granted" and grant["dates"] == ["2027-06-15", "2027-07-15"]
    assert grant["text"].count("\n") == 3 and grant["text"].endswith("by no later than 15 July 2027.")
    assert [f["marker"] for f in row["footnotes"]] == ["1", "2"]
    dump = json.dumps(data)
    assert not any(word in dump for word in ("Example", "Queen Street", "infrastructure.regulation", "PO Box"))
    _, data = ask("decision", "Wellington Electricity 2027", "--find", "15 July")
    assert len(data["results"][0]["passages"]) == 1 and "1 of 10" in data["meta"]["notes"][0]


def odd_letters() -> None:
    # Struck-out wording of an amended exemption must not be reported as current.
    code, data = ask("decision", "Crown Financing 2023", letter="enable_2023")
    dump = json.dumps(data["results"], ensure_ascii=False)
    assert code == 0 and "ticket is raised" in dump and "major fault alerts" not in dump
    assert data["meta"]["partial"] and "struck out" in data["meta"]["skipped_reasons"][0]
    code, data = ask("decision", "Powerco 2017", letter="scanned")
    assert code == 0 and data["results"][0]["text_available"] is False and data["meta"]["partial"] and data["results"][0]["url"].startswith("https://")
    code, data = ask("decision", "forum presentations")
    assert data["meta"]["partial"] and data["results"][0]["passages"] == []
    assert letters.mask("ring (04) 924 3749 or a.b@example.co.nz by 31 March 2026") == "ring [phone number left out] or [email address left out] by 31 March 2026"
    assert letters.mask("PH 0800 22 00 05, clause 2.11.1(1), $9,296.00, 2023/2024") == "PH 0800 22 00 05, clause 2.11.1(1), $9,296.00, 2023/2024"


def failures() -> None:
    for argv in (("decision", "Zzz"), ("decision", "exemption"), ("decision", "https://example.com/a.pdf"), ("list", "--sector", "gas"), ("list", "--company", "")):
        code, data = ask(*argv)
        assert code == 2 and data["results"] == [], argv
    assert ask("decision", "Wellington Electricity 2027", body=b"<html>")[0] == 6
    assert ask("list", indexes=dict.fromkeys(INDEXES, "<main></main>"))[0] == 6
    code, data = ask("list", indexes={**INDEXES, "fibre": Fail(5, "network error: timed out")})
    assert code == 0 and data["meta"]["partial"] and "fibre page missing" in data["meta"]["skipped_reasons"][0]
    missing = {**INDEXES, "fibre": Fail(5, "network error: timed out")}
    code, data = ask("decision", "Wellington Electricity 2027", indexes=missing)
    assert code == 0 and data["meta"]["partial"] and "fibre page missing" in data["meta"]["skipped_reasons"][0]
    assert ask("decision", "Tuatahi", indexes=missing)[0] == 5
    assert letters.mask("call +64 21 000 0000 or 021 000 0000.") == "call [phone number left out] or [phone number left out]."
    undated = pages("wellington_2027")
    undated[0]["rows"] = []
    undated[1]["rows"][0]["text"] = "Due on 15 July 2027."
    with patch.object(letters, "read_pdf", return_value=undated):
        assert letters.read_letter(b"")["letter_date"] is None
    code, data = ask("list", indexes=dict.fromkeys(INDEXES, Fail(4, "network error: blocked", "60")))
    assert code == 4 and data["error"]["retry_after"] == "60"


def reader() -> None:
    stream = zlib.compress(b"BT /F1 12 Tf 72 700 Td (Due by 1 April 2027) Tj ET")
    parts = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
             b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
             b"<</Length %d/Filter/FlateDecode>>stream\n%s\nendstream" % (len(stream), stream),
             b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    data, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(data))
        data += b"%d 0 obj%s endobj\n" % (number, part)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    data += b"xref\n0 6\n0000000000 65535 f \n%strailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (table, len(data))
    row, = read_pdf(data)[0]["rows"]
    assert (row["text"], row["y"]) == ("Due by 1 April 2027", 700)


def fixtures() -> None:
    index()
    letter()
    odd_letters()
    failures()
    reader()


if __name__ == "__main__":
    fixtures()
    raise SystemExit(run_contract_test(SKILL))
