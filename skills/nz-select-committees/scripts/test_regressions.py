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
]


class MembershipRegressionTable(unittest.TestCase):
    def test_rows(self):
        for name, html, expected in ROWS:
            with self.subTest(row=name):
                detail = sc.parse_detail(html, URL, "2026-12-14T00:00:00+13:00")
                self.assertEqual([(m["name"], m["role"]) for m in detail["membership"]], expected)


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromTestCase(MembershipRegressionTable))
    raise SystemExit(0 if result.wasSuccessful() else 1)
