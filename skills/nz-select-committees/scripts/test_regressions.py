#!/usr/bin/env python3
"""Cumulative membership-roster regression table from every review round.

Each row is (name, detail-page body, expected [(name, role)]). parliament.nz is not
fetched (its bot wall); rows use the committed fixtures plus synthetic markup.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import select_committees as sc  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
URL = "https://www.parliament.nz/en/pb/sc/make-a-submission/document/54SCFDT_SCF_TEST/example"
NAV = "<nav><ul><li>Members of Parliament</li><li>Bills</li><li>Hansard</li></ul></nav>"
ROSTER = "<ul><li>Aroha Example — Chairperson</li></ul>"
CHAIR = [("Aroha Example", "Chairperson")]
TWO = [("Aroha Example", "Chairperson"), ("Tane Example", "Member")]
ELIGIBILITY = "<h2>Membership eligibility</h2><ul><li>Must be a sitting Member of Parliament</li></ul>"


def page(body):
    return f"<html><body><h1>Example Bill</h1>{body}</body></html>"


def committee(items, heading="<h2>Committee membership</h2>"):
    return heading + "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"


ROWS = [
    # committed fixture
    ("fixture detail.html", (FIXTURES / "detail.html").read_text(encoding="utf-8"), TWO),
    # pre-review contract rows
    ("nav Members link and Deputy Chairperson",
     page(NAV + committee(["Aroha Example — Chairperson", "Jane Doe — Deputy Chairperson", "Tane Example — Member"])),
     [("Aroha Example", "Chairperson"), ("Jane Doe", "Deputy Chairperson"), ("Tane Example", "Member")]),
    # round 1 (#349 3bc792d): inline-markup headings
    ("r1 inline span heading", page(NAV + "<h2><span>Members</span></h2>" + ROSTER), CHAIR),
    ("r1 inline anchor/em heading", page('<h2><a id="members">Committee <em>membership</em></a></h2>' + ROSTER), CHAIR),
    ("r1 h3 span heading", page('<h3><span class="title">Membership</span></h3>' + ROSTER), CHAIR),
    # recheck 1 (#349 348dfc1): eligibility list before roster
    ("rc1 eligibility list before roster",
     page(ELIGIBILITY + committee(["Aroha Example — Chairperson", "Tane Example — Member"])
          + "<h2>Other</h2><ul><li>Not a member</li></ul>"), TWO),
    # recheck 2 (#349 baf2905)
    ("rc2 Current Select Committee <em>Members</em>:", page("<h2>Current Select Committee <em>Members</em>:</h2>" + ROSTER), CHAIR),
    ("rc2 Members of the committee", page("<h2>Members of the committee</h2>" + ROSTER), CHAIR),
    ("rc2 named committee membership", page("<h2>Finance and Expenditure Committee membership</h2>" + ROSTER), CHAIR),
    # fixer notes (d3ef9b6)
    ("fix biographies list before sectioned roster",
     page("<h2>Members</h2><ul><li>Download biographies</li></ul><section>" + ROSTER + "</section>"), CHAIR),
    ("fix ordered roster with inline markup and criteria section",
     page("<h2>Members of the <em>Health Committee</em></h2>"
          "<ol><li><a>Hana Example</a> &ndash; <strong>Deputy Chairperson</strong></li></ol>"
          "<h3>Committee membership criteria</h3><ul><li>Sam Example — Member</li></ul>"),
     [("Hana Example", "Deputy Chairperson")]),
    ("fix names-only roster", page(committee(["Tane Example"])), [("Tane Example", "Member")]),
    # recheck 3 (#349 d3ef9b6)
    ("rc3 parenthesised Chairperson", page(committee(["Aroha Example (Chairperson)", "Tane Example"])), TWO),
    ("rc3 roster plus unheaded related-links list",
     page(committee(["Aroha Example — Chairperson", "Tane Example — Member"])
          + "<ul><li><a href='/en/pb/sc/'>Select committees</a></li><li><a href='/en/pb/bills/'>Bills</a></li></ul>"), TWO),
    ("rc3 roster with party sub-lists",
     page("<h2>Committee membership</h2><ul><li>Aroha Example — Chairperson<ul><li>Labour Party</li></ul></li>"
          "<li>Tane Example — Member<ul><li>National Party</li></ul></li></ul>"), TWO),
    ("rc3 blurb list then roster under Members",
     page("<h2>Members</h2><ul><li>Committees have between 6 and 12 members</li><li>Members are appointed by the House</li></ul>"
          "<ul><li>Aroha Example — Chairperson</li><li>Tane Example — Member</li></ul>"), TWO),
    ("rc3 Name, Party — Role", page(committee(["Aroha Example, Labour — Chairperson"])), [("Aroha Example, Labour", "Chairperson")]),
    ("rc3 info role-first Chairperson: X", page(committee(["Chairperson: Aroha Example", "Member: Tane Example"])), TWO),
    # this round: parenthesised and role-first neighbours
    ("parenthesised Deputy Chairperson and Member",
     page(committee(["Aroha Example (Chairperson)", "Jane Doe (Deputy Chairperson)", "Tane Example (Member)"])),
     [("Aroha Example", "Chairperson"), ("Jane Doe", "Deputy Chairperson"), ("Tane Example", "Member")]),
    ("bracketed role and inner spaces", page(committee(["Aroha Example [Chairperson]", "Jane Doe ( deputy chairperson )"])),
     [("Aroha Example", "Chairperson"), ("Jane Doe", "Deputy Chairperson")]),
    ("parenthesised role in inline markup", page(committee(["<a href='/mp/aroha'>Aroha Example</a> <span>(Chairperson)</span>"])), CHAIR),
    ("title and MP suffix kept in name", page(committee(["Hon Aroha Example MP (Chairperson)"])), [("Hon Aroha Example MP", "Chairperson")]),
    ("party in parentheses before dash role", page(committee(["Aroha Example (Labour) — Chairperson"])),
     [("Aroha Example (Labour)", "Chairperson")]),
    ("party only in parentheses stays Member", page(committee(["Aroha Example (Labour)"])), [("Aroha Example (Labour)", "Member")]),
    ("role-first with dash", page(committee(["Deputy Chairperson – Jane Doe"])), [("Jane Doe", "Deputy Chairperson")]),
    ("parenthesised roster beats eligibility list",
     page(ELIGIBILITY + committee(["Aroha Example (Chairperson)", "Tane Example (Member)"])), TWO),
    ("parenthesised roster beats blurb list under Members",
     page("<h2>Members</h2><ul><li>Members are appointed by the House</li></ul>"
          "<ul><li>Aroha Example (Chairperson)</li><li>Tane Example (Member)</li></ul>"), TWO),
    ("Member of Parliament prose is not a role prefix", page(committee(["Member of Parliament for Ōhāriu"])),
     [("Member of Parliament for Ōhāriu", "Member")]),
    ("trailing Chairperson with comma", page(committee(["Aroha Example, Chairperson", "Tane Example: Member"])), TWO),
    # recheck 4 fresh probes (#349 fc73fad)
    ("rc4 em dash, en dash and colon roles in one list",
     page(committee(["Aroha Example — Chairperson", "Jane Doe – Deputy Chairperson", "Tane Example: Member"])),
     [("Aroha Example", "Chairperson"), ("Jane Doe", "Deputy Chairperson"), ("Tane Example", "Member")]),
    ("rc4 constituency brackets with and without a role",
     page(committee(["Aroha Example (Te Tai Tokerau) — Chairperson", "Tane Example (Ōhāriu)"])),
     [("Aroha Example (Te Tai Tokerau)", "Chairperson"), ("Tane Example (Ōhāriu)", "Member")]),
    ("rc4 inline role-first colon and en dash",
     page(committee(["<strong>Chairperson:</strong> Aroha Example", "<strong>Deputy Chairperson</strong> – Jane Doe"])),
     [("Aroha Example", "Chairperson"), ("Jane Doe", "Deputy Chairperson")]),
    ("rc4 adjacent officer list and ordinary member list",
     page("<h2>Committee membership</h2><ul><li>Aroha Example — Chairperson</li><li>Jane Doe — Deputy Chairperson</li></ul>"
          "<ul><li>Tane Example</li><li>Moana Example</li></ul>"),
     [("Aroha Example", "Chairperson"), ("Jane Doe", "Deputy Chairperson"), ("Tane Example", "Member"), ("Moana Example", "Member")]),
    ("rc4 current roster followed by a Former members paragraph list",
     "<h1>Health Committee</h1><h2>Committee membership</h2>"
     "<ul><li>Aroha Example — Chairperson</li><li>Tane Example (Te Tai Tokerau)</li></ul>"
     "<p>Former members</p><ul><li>Moana Example (Member)</li></ul>",
     [("Aroha Example", "Chairperson"), ("Tane Example (Te Tai Tokerau)", "Member")]),
    # this round: neighbours of the former-label and officer-list fixes
    ("Past members label in strong inside a paragraph",
     page(committee(["Aroha Example (Chairperson)", "Tane Example"])
          + "<p><strong>Past members:</strong></p><ul><li>Moana Example (Deputy Chairperson)</li></ul>"), TWO),
    ("Previous members as a div label with roles",
     page(committee(["Aroha Example — Chairperson", "Tane Example — Member"])
          + "<div>Previous committee members</div><ol><li>Moana Example — Chairperson</li></ol>"), TWO),
    ("former list before a Current members label",
     page("<h2>Committee membership</h2><p>Former members</p><ul><li>Moana Example (Chairperson)</li></ul>"
          "<p>Current members</p><ul><li>Aroha Example (Chairperson)</li><li>Tane Example</li></ul>"), TWO),
    ("past-members sentence then current members clause",
     page("<h2>Members</h2><p>Past members are listed in the archive. Current members:</p>"
          "<ul><li>Aroha Example (Chairperson)</li><li>Tane Example (Member)</li></ul>"), TWO),
    ("only a former list yields no roster",
     page("<h2>Committee membership</h2><p>Former members</p><ul><li>Moana Example (Chairperson)</li></ul>"), []),
    ("officer list followed by a blurb list stays officers only",
     page("<h2>Members</h2><ul><li>Aroha Example — Chairperson</li><li>Jane Doe — Deputy Chairperson</li></ul>"
          "<ul><li>Members are appointed by the House</li><li>Download biographies</li></ul>"),
     [("Aroha Example", "Chairperson"), ("Jane Doe", "Deputy Chairperson")]),
    ("ordinary members list before the officer list",
     page("<h2>Committee membership</h2><ul><li>Hon Tane Example MP</li><li>Moana te Example</li></ul>"
          "<ul><li>Chairperson: Aroha Example</li></ul>"),
     [("Hon Tane Example MP", "Member"), ("Moana te Example", "Member"), ("Aroha Example", "Chairperson")]),
    ("officer list does not absorb a list under the next heading",
     page("<h2>Committee membership</h2><ul><li>Aroha Example — Chairperson</li></ul>"
          "<h2>Staff</h2><ul><li>Clerk Example</li></ul>"), CHAIR),
    # recheck 5 (#349 8e2935f): a sentence mentioning former members is not a former label
    ("rc5 intro sentence mentioning former members keeps the roster",
     "<h1>Health Committee</h1><h2>Committee membership</h2>"
     "<p>The list below shows the current roster and excludes former members.</p>"
     "<ul><li>Aroha Example — Chairperson</li><li>Tane Example — Member</li></ul>", TWO),
    ("rc5 Previous members of the committee label still excluded",
     page(committee(["Aroha Example — Chairperson", "Tane Example — Member"])
          + "<p>Previous members of the committee:</p><ul><li>Moana Example — Chairperson</li></ul>"), TWO),
    ("rc5 Former members heading still excluded",
     page(committee(["Aroha Example — Chairperson", "Tane Example — Member"])
          + "<h3>Former members</h3><ul><li>Moana Example — Member</li></ul>"), TWO),
    # recheck 6 (#349 250dddd): a dated former-members label still excludes the former member
    ("rc6 dated Former members label excludes the former member",
     "<h1>Health Committee</h1><h2>Committee membership</h2>"
     "<ul><li>Aroha Example — Chairperson</li></ul>"
     "<p><strong>Former members (2020–2023):</strong></p>"
     "<ul><li>Moana Example — Member</li></ul>", CHAIR),
    ("rc6 Former members since 2023 label excludes the former member",
     page(committee(["Aroha Example — Chairperson", "Tane Example — Member"])
          + "<p>Former members, 2020-2023:</p><ul><li>Moana Example — Member</li></ul>"), TWO),
    ("rc6 Current members (2023–present) label keeps the roster",
     page("<h2>Committee membership</h2><p>Current members (2023–present):</p>"
          "<ul><li>Aroha Example (Chairperson)</li><li>Tane Example</li></ul>"), TWO),
]


class MembershipRegressionTable(unittest.TestCase):
    def test_rows(self):
        for name, html, expected in ROWS:
            with self.subTest(row=name):
                detail = sc.parse_detail(html, URL, "2026-12-14T00:00:00+13:00")
                self.assertEqual([(m["name"], m["role"]) for m in detail["membership"]], expected)


MAINTENANCE = "<html><head><title>Maintenance</title></head><body><h1>Back soon</h1></body></html>"
# (name, fetch outcome, argv, expected exit): 6 schema, 5 transport, 4 blocked.
EXIT_ROWS = [
    ("rc4 committees plain HTTP 200 maintenance page", MAINTENANCE, ["committees", "--json"], 6),
    ("rc4 committees transport error", "fetch_error", ["committees", "--json"], 5),
    ("rc4 committees blocked fetch", "blocked", ["committees", "--json"], 4),
    ("committees captcha page in a 200", "<html><body>Radware captcha page</body></html>", ["committees", "--json"], 4),
]


class ExitCodeRegressionTable(unittest.TestCase):
    def test_rows(self):
        import contextlib, importlib.util, io
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location("nz_select_committees_cli", Path(__file__).resolve().parent / "cli.py")
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)

        def outcome(body):
            def fake_fetch(url, **_kw):
                if body == "fetch_error":
                    raise cli.nzfetch.FetchError(f"{url} unavailable after 1 attempt(s) (timed out)")
                if body == "blocked":
                    raise cli.nzfetch.Blocked(f"{url} blocked after 1 attempt(s) (HTTP 403)")
                return body
            return fake_fetch

        for name, body, argv, expected in EXIT_ROWS:
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(row=name), patch.object(cli.nzfetch, "fetch_text", side_effect=outcome(body)), \
                    patch.object(sys, "argv", ["cli.py", *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main()
            with self.subTest(row=name):
                self.assertEqual(code, expected, err.getvalue())
                self.assertNotIn("Traceback", err.getvalue())


if __name__ == "__main__":
    suite = unittest.TestSuite()
    for case in (MembershipRegressionTable, ExitCodeRegressionTable):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
