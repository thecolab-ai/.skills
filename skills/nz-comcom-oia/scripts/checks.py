#!/usr/bin/env python3
"""Offline checks on trimmed copies of the real register pages."""
import re

import cli
import support
from harness import FIXTURES, check, offline, text

LIVE_PROBES = ((("search", "chatbots"), 1), (("recent", "--category", "Grocery"), 5))
REGISTER = (FIXTURES / "register.html").read_bytes()
NONE = (FIXTURES / "none.html").read_bytes()
FULL = {"q=&size=500&sort=recent&page=1": REGISTER}
LOOSE = {**FULL, **{f"q={query}&size=500&sort=recent&page=1": REGISTER for query in ("lenders", "complaints")}}


def changed(old: str, new: str, count: int = 0) -> dict:
    page = REGISTER.decode()
    assert re.search(old, page, re.S), old
    return {"page=1": re.sub(old, new, page, count=count, flags=re.S).encode()}


def full_register_search():
    pages = {
        "q=26.041&size=500&sort=recent&page=1": NONE,
        "q=&size=500&sort=recent&page=1": REGISTER.replace(
            b"OIA26.041 \xe2\x80\x93 Complaints against Woolworths", b"Complaints against a grocery retailer"
        ),
    }
    assert b"Complaints against a grocery retailer" in pages["q=&size=500&sort=recent&page=1"]
    code, data = offline(pages, "search", "26.041")
    check("search uses the full register and the reference field",
          code == 0 and [r["reference"] for r in data["results"]] == ["OIA 26.041"], data)


def run() -> None:
    full_register_search()
    code, data = offline(changed("Complaints of chatbots", "Attachments to OIA 21.105"), "get", "21.105")
    check("a reference mentioned in the title is not the response reference", code == 0 and not data["results"])
    code, data = offline(changed("23 Sep 2026", "soon", 1), "recent", "--from", "2026-01-01")
    check("date filter flags omitted unknown dates", code == 0 and not data["meta"]["complete"])
    check("a number must not override other search terms", not cli.in_title("26.039 dairy", "OIA26.039 chatbots"))
    check("truncated results are refused", offline({"page=1": REGISTER.split(b"</body>")[0]}, "recent")[0] == 6)
    check("plain search distinguishes loose results", "loose |" in text(LOOSE, "search", "lenders", "--loose"))
    from pathlib import Path
    guide = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    check("licence link and exception", "https://www.comcom.govt.nz/using-our-website/copyright/" in guide and "third-party" in guide)
    code, data = offline(FULL, "search", "chatbots")
    first = data["results"][0]
    check("a title match", code == 0 and len(data["results"]) == 1 and first["reference"] == "OIA 26.039" and first["response_date"] == "2026-09-23", data)
    check("document link and file", first["document_url"].startswith("https://www.comcom.govt.nz/assets/") and first["file"] == "1.2 MB, pdf", first)
    check("full-register title search is complete", data["meta"]["complete"], data["meta"])
    code, data = offline(FULL, "search", "lenders")
    check("lenders does not bring back letters", {r["reference"] for r in data["results"]} == {"OIA 23.157", "18.145"}, data)
    code, data = offline(LOOSE, "search", "complaints", "--loose")
    kinds = [r["match"] for r in data["results"]]
    check("loose matches come last and are marked", kinds == sorted(kinds) and "loose" in kinds, kinds)
    check("complaints finds complained", any("complained about" in r["title"] for r in data["results"] if r["match"] != "loose"), data)
    code, data = offline(FULL, "search", "supermarket", "banana")
    check("no title with all the words", code == 0 and data["results"] == [] and data["meta"]["complete"], data)
    code, data = offline(FULL, "search", "zzqxv")
    check("a complete full-register scan can show no matching title", code == 0 and data["results"] == [] and data["meta"]["total"] == 0 and data["meta"]["complete"], data)
    check("empty answer in words", "No matching records." in text(FULL, "search", "zzqxv"))

    code, data = offline(FULL, "recent", "--limit", "3")
    check("newest first, and cut lists say so", data["results"][0]["response_date"] == "2026-09-23" and data["meta"]["total"] == 11 and not data["meta"]["complete"], data)
    code, data = offline(FULL, "recent", "--category", "grocery", "--from", "2026-09-22")
    check("topic and date filters", code == 0 and [r["reference"] for r in data["results"]] == ["OIA 26.044", "OIA 26.041"], data)
    code, data = offline(FULL, "get", "OIA 24.113")
    check("one response with several references", code == 0 and len(data["results"]) == 1 and "24.110" in data["results"][0]["reference"], data)
    code, data = offline(FULL, "get", "26.999")
    check("a reference not on the register", code == 0 and data["results"] == [] and "No response with reference 26.999" in data["meta"]["note"], data)
    code, data = offline(FULL, "categories")
    check("categories are counted, with those left blank", code == 0 and {r["category"]: r["responses"] for r in data["results"]}["Grocery"] == 3 and
          data["results"][-1]["responses"] >= 1, data)

    for bad, words in ((("recent", "--category", "lenders"), "Choose from"), (("get", "chatbots"), "such as 26.039"), (("search", "???"), "at least one word"),
                       (("recent", "--from", "2026-09-22", "--to", "2026-09-01"), "after"), (("search", ""), "empty")):
        code, data = offline(FULL, *bad)
        check(f"refuses {' '.join(bad)}", code == 2 and words in data["error"]["message"], data)

    code, data = offline(changed("23 Sep 2026", "soon", 1), "recent")
    check("an unreadable date keeps the record and says so", code == 0 and data["meta"]["total"] == 11 and "no readable date" in str(data["meta"]["warnings"]), data["meta"])
    code, data = offline(changed(r'download-document-result__file-title', "title", 1), "recent")
    check("one odd entry is counted and the rest returned", code == 0 and data["meta"]["total"] == 10 and data["meta"]["skipped_records"] == 1 and not data["meta"]["complete"], data["meta"])
    code, data = offline(changed(r'download-document-result__file-title', "title"), "recent")
    check("no readable entries is an error", code == 6, data)
    code, data = offline({"page=1": changed(':total="11"', ':total="15"')["page=1"], "page=2": NONE}, "recent")
    check("a short list is partial", code == 0 and not data["meta"]["complete"] and "reports 15" in str(data["meta"]["warnings"]), data["meta"])
    code, data = offline({"page=1": NONE.replace(b"No results found.", b"")}, "search", "zzqxv")
    check("no results without the notice is an error", code == 6, data)
    code, data = offline({"page=1": NONE}, "recent")
    check("an empty register is an error", code == 6, data)
    code, data = offline({"page=1": b"<html><body>Sorry</body></html>"}, "recent")
    check("another page is an error", code == 6, data)
    code, data = offline({"page=1": support.SkillError(4, "network error: blocked")}, "recent")
    check("a block is reported", code == 4 and data["results"] == [], data)
    second = {"page=1": changed(':total="11"', ':total="22"')["page=1"], "page=2": REGISTER.replace(b':total="11"', b':total="22"').replace(b"/assets/", b"/assets/two/")}
    code, data = offline(second, "recent", "--limit", "100")
    check("further pages are read", code == 0 and data["meta"]["total"] == 22 and data["meta"]["complete"], data["meta"])
    check("references written many ways", cli.number_parts("21.015, 21.016 & 21.017") == {(21, 15), (21, 16), (21, 17)} and cli.number_parts("OIA-23.001") == {(23, 1)})


if __name__ == "__main__":
    run()
