#!/usr/bin/env python3
"""Offline tests over a trimmed index page, trimmed library records and small made-up PDFs."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

import cli
from common import nzfetch

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
from contract_test import run_contract_test  # noqa: E402

DATA = json.loads((SKILL / "tests/fixtures/directions.json").read_text(encoding="utf-8"))
WORDS = ["Harbourmaster's Direction 6/2026", "This applies outbound after 0900 and before 1600 on Saturday 14 November 2026",
         "unless advised otherwise. It affects vessels", "over 500 GRT.", "It will last until the event is over.",
         "DATED at Wellington this 11 day of November 2026.", "Page 1 of 1"]


def pdf(*pages) -> bytes:
    """A minimal PDF: one text line per string, and an empty page for an empty list."""
    kids, objects = [], ["<< /Type /Catalog /Pages 2 0 R >>", "", "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
                         "/Encoding /WinAnsiEncoding /FirstChar 32 /LastChar 126 /Widths [" + "500 " * 95 + "] >>"]
    for lines in pages:
        draw = "".join(f"BT /F 10 Tf 1 0 0 1 50 {780 - 14 * n} Tm ({text}) Tj ET\n" for n, text in enumerate(lines))
        kids.append(f"{len(objects) + 1} 0 R")
        objects += [f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F 3 0 R >> >> /Contents {len(objects) + 2} 0 R >>",
                    f"<< /Length {len(draw)} >>\nstream\n{draw}endstream"]
    objects[1] = f"<< /Type /Pages /Count {len(kids)} /Kids [{' '.join(kids)}] >>"
    out, places = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        places.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    table = f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{p:010d} 00000 n \n" for p in places)
    return out + (table + f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{len(out)}\n%%EOF").encode()


def run(*argv, index=None, library=None, file=None):
    asked = []

    def reply(url, **_):
        asked.append(url)
        body = (index or DATA["index"]) if url == cli.URL else (library or json.dumps(DATA["library"])) if "search?" in url else (file or pdf(WORDS))
        if isinstance(body, Exception):
            raise body
        return body.encode() if isinstance(body, str) else body, "x", url

    with patch.object(nzfetch, "fetch_bytes", side_effect=reply):
        data = cli.run([*argv, "--json"])
    data["asked"] = asked
    return data


def listing():
    data = run("list")
    assert [(r["direction"], r["published"]) for r in data["results"]] == [("6/2026", "2026-11-11"), ("1C/2023", "2026-11-04"), ("3/2019", "2019-08-06")]
    assert data["meta"]["latest_data"] == "2026-11-19T10:06:00+13:00" and data["meta"]["complete"] and len(data["asked"]) == 1
    data = run("list", "--all")
    assert [r["direction"] for r in data["results"] if not r["on_in_force_page"]] == ["5/2025", "1/2021"]
    assert "does not say there whether" in data["meta"]["note"]
    half = run("list", "--all", library=nzfetch.FetchError("timeout"))
    assert len(half["results"]) == 3 and not half["meta"]["complete"] and "could not be read" in half["meta"]["note"]
    odd = run("list", index=DATA["index"].replace("04 Nov 2026", "soon"))
    assert len(odd["results"]) == 2 and not odd["meta"]["complete"]
    none = run("list", index=DATA["index"].split('<div class="document-link">')[0] + "Updated November 19, 2026 at 10:06 AM</html>")
    assert "error" not in none and none["results"] == [] and none["meta"]["complete"] and "lists no directions" in none["meta"]["note"]


def reading():
    data = run("read", "6/2026")
    row, = data["results"]
    assert row["dated"] == "11 day of November 2026" and data["meta"]["complete"] and len(data["asked"]) == 2
    # The day a direction covers is only in its text, and can be long past while the page still lists it.
    assert row["statements_about_timing"][0].endswith("before 1600 on Saturday 14 November 2026 unless advised otherwise.")
    assert row["statements_about_timing"][1:] == ["It will last until the event is over."]
    assert "over 500 GRT." in row["text"]
    old, = run("read", "1/2021")["results"]
    assert old["on_in_force_page"] is False
    part = run("read", "1c/2023", file=pdf(WORDS, []))
    assert part["results"][0]["pages_not_fully_read"] == [2] and not part["meta"]["complete"] and "Open the file" in part["meta"]["note"]


def failures():
    assert "the council has 6/2026" in run("read", "7/2026")["error"]["message"]
    for argv in (("read", "7/2026"), ("read", "falcon"), ("read",), ()):
        assert run(*argv)["error"]["code"] == 2
    for index in ("<html></html>", DATA["index"].replace("in force", "listed"), DATA["index"].replace("Published", "Issued")):
        assert run("list", index=index)["error"]["code"] == 6
    for file in (b"<html></html>", pdf([])):
        assert run("read", "6/2026", file=file)["error"]["code"] == 6
    for exc, code in ((nzfetch.Blocked("block"), 4), (nzfetch.FetchError("timeout"), 5)):
        assert run("list", index=exc)["error"]["code"] == code
        assert run("read", "6/2026", file=exc)["error"]["code"] == code
        assert run("read", "1/2021", library=exc)["error"]["code"] == code


def regression():
    import copy
    for body in (nzfetch.WrongPage("HTTP 206"), nzfetch.UnexpectedReply("HTTP 400"),
                 DATA["index"].replace("November 19", "November 39"),
                 DATA["index"].replace('class="document-link"', 'class="other"')):
        assert run("list", index=body)["error"]["code"] == 6
    assert run("list", index=DATA["index"].replace("November", "July"))["meta"]["latest_data"].endswith("+12:00")
    assert run("read", " ")["error"]["code"] == 2
    for value in (None, ""):
        bad = copy.deepcopy(DATA["library"])
        row = next(r for r in bad["results"] if "1/2021" in r["title"])
        row["fileURL"] = value
        assert run("read", "1/2021", library=json.dumps(bad))["error"]["code"] == 6
        data = run("list", "--all", library=json.dumps(bad))
        assert not data["meta"]["complete"] and "file" in data["meta"]["note"]
        row["title"] = value
        data = run("list", "--all", library=json.dumps(bad))
        assert not data["meta"]["complete"] and "unreadable" in data["meta"]["note"]
    for body in ('{"results": [], "meta": {"count": 0}, "error": "offline"}', '{"results": [], "meta": {"count": -1}}'):
        assert run("read", "1/2021", library=body)["error"]["code"] == 6
    broken = DATA["index"].replace("04 Nov 2026", "soon")
    data = run("list", "--all", index=broken)
    assert all(r["on_in_force_page"] is not False for r in data["results"])
    assert run("read", "7/2026", index=broken)["error"]["code"] == 6
    changed = DATA["index"].replace("Direction 1C/2023", "Direction unknown")
    assert not run("list", index=changed)["meta"]["complete"]


if __name__ == "__main__":
    regression()
    listing()
    reading()
    failures()
    raise SystemExit(run_contract_test(SKILL))
