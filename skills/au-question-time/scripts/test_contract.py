"""Offline oral question and answer block checks."""
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import cli
from contract_test import run_contract_test

SKILL = Path(__file__).resolve().parents[1]
XML = (SKILL / "tests/fixtures/sample.xml").read_bytes()


def check(*args, body=XML, chamber="senate", sitting="2020-03-02", final=None):
    url = cli.ROOT + cli.HOUSES.get(chamber, ("",))[0] + "/" + sitting + ".xml"
    response = (body, "application/xml", final or url) if isinstance(body, bytes) else body
    with patch.object(cli.nzfetch, "fetch_bytes", side_effect=[response]):
        return cli.run([chamber, sitting, *args, "--json"])


def fixtures():
    data = check()
    first, second = data["results"]
    assert data["meta"]["proof_flag"] == "1" and data["meta"]["total_blocks"] == 2
    assert first["paragraphs"] == ["Member A (14:01): Sample question?", "Member C interjecting"]
    assert first["opening_speaker"] == "Member A" and second["opening_speaker"] == "Member B"
    assert second["kind"] == "answer" and second["page"] == "8"
    assert check("--search", "TOPIC")["results"] == [first, second]
    assert check("--search", "response")["results"] == [second]
    assert check("--search", "absent")["meta"]["returned"] == 0
    for before, after in [(b'href="A"', b'href="B"'), (b"MemberQuestion", b"MemberAnswer"),
                          (b"<talk.text/>", b"<talk.text>Extra</talk.text>")]:
        result = check(body=XML.replace(before, after))
        assert result["meta"]["partial"] and result["meta"]["skipped"][0]["position"] == 1
        assert result["results"] == [second]


def check_speakers():
    for label, query in [("O'Neil-Jones, Sen Jane", "Jāne O’Neil–Jones"),
                         ("Example, Robin Alex MP", "Robin Example"),
                         ("Example, Robin Alex MP", "Robin Alex Example")]:
        # Change only the metadata. The paragraph still uses the short printed label.
        body = XML.replace(b"Member A</name>", label.encode() + b"</name>"
                           b"<electorate>Example North</electorate><party>EX</party>")
        row, = check("--search", query, body=body)["results"]
        assert row["opening_speaker"] == label and row["position"] == 1
        assert (row["opening_electorate"], row["opening_party"]) == ("Example North", "EX")
        assert check("--search", label, body=body)["results"] == [row]
        assert row["paragraphs"] == check()["results"][0]["paragraphs"]
        with patch.object(cli, "run", return_value=check("--search", query, body=body)), redirect_stdout(io.StringIO()) as out:
            assert cli.main(["senate", "2020-03-02", "--search", query]) == 0
        assert f"{label} | Example North | EX | p7" in out.getvalue()
    assert check()["results"][1]["opening_party"] is None
    ambiguous = XML.replace(b"</name>", b"</name><party>A</party><party>B</party>"
                            b"<electorate>East<other/>West</electorate>", 1)
    first, second = check(body=ambiguous)["results"]
    assert first["opening_party"] is None and first["opening_electorate"] is None
    assert [first, second] == check()["results"]


def hostile():
    for value in (b"", XML[:-12], XML.replace(b"QUESTIONS WITHOUT NOTICE", b"OTHER"),
                  XML.replace(b"name.id", b"identifier"), XML.replace(b"2020", b"2019")):
        assert check(body=value)["error"]["code"] == 6
    assert check(chamber="house")["error"]["code"] == 6
    assert check(chamber="other")["error"]["code"] == 2
    assert check(sitting="2999-01-01")["error"]["code"] == 2
    assert check("--search", " ")["error"]["code"] == 2
    assert check(body=cli.nzfetch.Blocked("403"))["error"]["code"] == 4
    assert check(body=cli.nzfetch.FetchError("timeout"))["error"]["code"] == 5
    error = check(body=cli.nzfetch.RateLimited("429", retry_after="15"))["error"]
    assert error["code"] == 4 and error["retry_after"] == "15"


def check_empty_listing():
    # A complete search may find nothing. A heading alone cannot establish that.
    result = check("--search", "qzxwxyunlikely")
    assert result["results"] == [] and result["meta"]["total_blocks"] == 2 and "error" not in result
    heading = (SKILL / "tests/fixtures/house-heading.xml").read_bytes()
    assert check(body=heading, chamber="house", sitting="2026-11-25")["error"]["code"] == 6
    # House files can have several separate Questions Without Notice sections.
    extra = b"<debate><debateinfo><type>QUESTIONS WITHOUT NOTICE</type></debateinfo></debate>"
    mixed = XML.replace(b"</chamber.xscript>", extra + b"</chamber.xscript>")
    for partial in (mixed, XML.replace(b"question>", b"other>")):
        answer = check("--search", "response", body=partial)
        assert answer["meta"]["partial"] and answer["meta"]["coverage_issues"]
        assert [r["kind"] for r in answer["results"]] == ["answer"]
        assert check("--search", "absent", body=partial)["error"]["code"] == 6
    for body in (XML.replace(b"</hansard>", b'<link rel=" Next "/></hansard>'),
                 XML.replace(b"question>", b"other>"),
                 XML.replace(b"question>", b"other>").replace(b"answer>", b"other>"),
                 XML.replace(b"</hansard>", b'<link rel="next"/></hansard>'),
                 XML.replace(b'href="A"', b'href="B"')):
        assert check("--search", "absent", body=body)["error"]["code"] == 6
    assert check("--search", "absent", final=cli.ROOT)["error"]["code"] == 6


if __name__ == "__main__":
    check_speakers()
    check_empty_listing()
    assert cli.plain("Hawke's Bay 2026-27") == cli.plain("Hāwke’s Bay 2026–27") == "hawkes bay 2026 27"
    assert cli.plain(" ’ ") == ""
    fixtures()
    hostile()
    raise SystemExit(run_contract_test(SKILL))
