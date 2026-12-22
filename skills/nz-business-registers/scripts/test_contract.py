#!/usr/bin/env python3
"""Deterministic contract test: repository checks plus an offline copy of each register's page flow."""
import contextlib
import io
import json
import re
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL.parents[1] / "lib"))
sys.path.insert(0, str(SKILL / "scripts"))

import cli  # noqa: E402
import registers  # noqa: E402
from contract_test import audit_skill  # noqa: E402

PAGES = {path.stem: path.read_text(encoding="utf-8") for path in (SKILL / "tests/fixtures").glob("*.html")}


def many(first, last, total, copies=None):
    """A results page with several rows, built from the one-row fixture."""
    page = PAGES["society-results"]
    row = page[page.index('<div class="appRecord '):page.rindex("<a>1</a>")]
    rows = [row.replace("(227038)", f"({n})") for n in range(first, last + 1)][:copies]
    size = page[:page.index("Displaying")]
    return f"{size}Displaying {first}-{last} of {total} results. {''.join(rows)}"


class Register:
    """Answers the same requests, in the same order, as the live site."""

    def __init__(self, kind, **changes):
        self.kind, self.sent = kind, []
        self.pages = {name.removeprefix(f"{kind}-"): text for name, text in PAGES.items() if name.startswith(kind)}
        self.pages.update(changes)

    def fetch_bytes(self, url, data=None, **_):
        fields = dict(urllib.parse.parse_qsl((data or b"").decode(), keep_blank_values=True))
        self.sent.append(fields)
        name = fields.get("_CBNAME_")
        key = {None: "form", "buttonPush": "results", "invokeMenuCb": "record", "pageSizeChange": "fifty",
               "selectPage": "next", "tabSelect": "services" if self.kind == "fsp" else "officers"}[name]
        page = self.pages[key]
        if isinstance(page, Exception):
            raise page
        return page.encode(), "text/html", url


class Registers(unittest.TestCase):
    def run_cli(self, *argv, json_flag=True, **changes):
        self.site = Register(argv[0].split("-")[0] if argv else "fsp", **changes)
        out = io.StringIO()
        with mock.patch.object(cli.nzfetch, "fetch_bytes", self.site.fetch_bytes), mock.patch.object(registers.time, "sleep"), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main([*argv, *(["--json"] if json_flag else [])])
        return code, json.loads(out.getvalue()) if json_flag else out.getvalue()

    def test_provider_record(self):
        code, payload = self.run_cli("fsp-get", "550746")
        self.assertEqual(code, 0, payload)
        record = payload["results"][0]
        self.assertEqual((record["name"], record["number"], record["status"]), ("SHARESIES LIMITED", "FSP550746", "Registered"))
        advice = next(s for s in record["services"] if s["service"].startswith("Financial advice"))
        self.assertEqual((advice["status"], advice["licence_classes"], advice["licensed_from"]), ("Licensed", "Class 3", "2025-05-19"))
        self.assertIn("FSCL", record["dispute_resolution_schemes"][0]["name"])

    def test_past_services_are_not_shown_as_current(self):
        record = self.run_cli("fsp-get", "FSP550746")[1]["results"][0]
        self.assertEqual((len(record["services"]), len(record["past_services"])), (7, 6))
        self.assertNotIn("Expired", [s["status"] for s in record["services"]])

    def test_society_record(self):
        record = self.run_cli("society-get", "227038")[1]["results"][0]
        self.assertEqual((record["reregistered"], record["act"], record["incorporated"]), ("2026-03-12", "2022", "1911-06-06"))
        self.assertEqual(record["status_history"][0], {"status": "Dissolved", "from": "2023-09-04", "to": "2023-10-03"})
        self.assertNotIn("officers", record)

    def test_officers_only_when_asked(self):
        record = self.run_cli("society-get", "227038", "--officers")[1]["results"][0]
        self.assertEqual(record["officers"][0], {"name": "Alex EXAMPLE", "role": "Society Officer", "from": "2026-03-12"})

    def test_street_addresses_are_never_returned(self):
        for argv in (("society-search", "tennis"), ("society-get", "227038", "--officers"), ("fsp-get", "550746"), ("fsp-search", "shares")):
            for json_flag in (True, False):
                code, output = self.run_cli(*argv, json_flag=json_flag)
                self.assertEqual(code, 0)
                self.assertIsNone(re.search(r"Example Street|Exampleville|A Person|Customhouse|Lambton Quay", str(output)), argv)
        self.assertEqual(self.run_cli("society-search", "tennis")[1]["results"][0]["town"], "Dunedin 9013")

    def test_town_is_left_out_when_unsure(self):
        for address in ("12 High Street, 9013, New Zealand", "Flat 2, 1 Example Street, New Zealand", "", None):
            self.assertIsNone(registers.locality(address))
        self.assertEqual(registers.locality("Level 1, 5 George Street, Sydney, Australia"), "outside New Zealand (Australia)")

    def test_second_page_and_totals(self):
        code, payload = self.run_cli("society-search", "tennis", "--page", "2", results=many(1, 10, 70), fifty=many(1, 50, 70), next=many(51, 70, 70))
        self.assertEqual((code, len(payload["results"])), (0, 20))
        self.assertEqual({k: payload["meta"][k] for k in ("total", "returned", "page", "complete")},
                         {"total": 70, "returned": 20, "page": 2, "complete": False})
        self.assertNotIn("next_page", payload["meta"])
        first = self.run_cli("society-search", "tennis", results=many(1, 10, 70), fifty=many(1, 50, 70))[1]
        self.assertEqual((first["meta"]["next_page"], first["meta"]["complete"]), (2, False))

    def test_wrong_or_short_page_is_an_error(self):
        for changes in ({"next": many(1, 50, 70)}, {"fifty": many(1, 50, 70, copies=49)}):
            code, payload = self.run_cli("society-search", "tennis", "--page", "2", **{"results": many(1, 10, 70), "fifty": many(1, 50, 70), **changes})
            self.assertEqual((code, payload["results"]), (6, []))
        self.assertEqual(self.run_cli("society-search", "tennis", "--page", "9", results=many(1, 10, 70), fifty=many(1, 50, 70))[0], 2)

    def test_status_filter_is_sent(self):
        self.run_cli("society-search", "tennis", "--status", "external-administration")
        self.assertEqual(self.site.sent[1]["Status"], "externalAdmin")

    def test_no_match_says_what_it_does_not_mean(self):
        code, payload = self.run_cli("fsp-search", "zzqq", results="No search results found")
        self.assertEqual((code, payload["results"], payload["meta"]["total"]), (0, [], 0))
        self.assertIn("does not show", payload["meta"]["note"])

    def test_unknown_or_ambiguous_number_is_an_error(self):
        self.assertEqual(self.run_cli("fsp-get", "550747")[0], 2)
        twice = many(1, 2, 2)
        code, payload = self.run_cli("society-get", "9429042700838", results=twice)
        self.assertEqual(code, 2)
        self.assertIn("2 records", payload["error"]["message"])

    def test_bad_input(self):
        for argv in (("fsp-get", "sharesies"), ("society-get", "FSP1"), ("fsp-search", " "), ("society-search", "x" * 101),
                     ("society-search", "tennis", "--page", "0"), ("society-search", "tennis", "--status", "asleep"), ()):
            self.assertEqual(self.run_cli(*argv)[0], 2, argv)

    def test_changed_pages_fail_closed(self):
        services = PAGES["fsp-services"]
        cases = [(("fsp-search", "a b"), {"form": "<html>Maintenance</html>"}), (("fsp-search", "a b"), {"results": "<p>Results</p>"}),
                 (("fsp-search", "a b"), {"results": PAGES["fsp-results"].replace("(FSP550746)", "")}),
                 (("fsp-search", "a b"), {"results": PAGES["fsp-results"].replace("04-May-2017", "last May")}),
                 (("fsp-get", "550746"), {"record": PAGES["fsp-record"].replace("FSP550746", "FSP1")}),
                 (("fsp-get", "550746"), {"services": services.replace("serviceGroupName", "renamed")}),
                 (("fsp-get", "550746"), {"services": services.replace("appRecordServiceInformation", "renamed")}),
                 (("society-get", "227038", "--officers"), {"record": PAGES["society-record"].replace("Officers", "People")}),
                 (("society-get", "227038", "--officers"), {"officers": PAGES["society-officers"].replace("activeOfficers", "currentOfficers")}),
                 (("society-get", "227038", "--officers"), {"officers": PAGES["society-officers"].replace("RoleSubType", "RoleKind")})]
        for argv, changes in cases:
            with self.subTest(argv=argv, changes=list(changes)):
                code, payload = self.run_cli(*argv, **changes)
                self.assertEqual((code, payload["results"]), (6, []))

    def test_blocked_and_down(self):
        self.assertEqual(self.run_cli("fsp-search", "shares", form=cli.nzfetch.Blocked("403"))[0], 4)
        self.assertEqual(self.run_cli("fsp-search", "shares", results=cli.nzfetch.FetchError("timed out"))[0], 5)
        self.assertEqual(self.run_cli("fsp-get", "550746", record="There has been an unexpected system error.")[0], 5)

    def test_form_cannot_send_us_elsewhere(self):
        form = PAGES["fsp-form"].replace("fsp-app.companiesoffice.govt.nz", "example.com")
        self.assertEqual(self.run_cli("fsp-search", "shares", form=form)[0], 6)


def main() -> int:
    result = audit_skill(SKILL)
    outcome = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(Registers))
    result["fixture_assertions"] = int(result.get("fixture_assertions", 0)) + outcome.testsRun
    result["checks"].append("register_fixtures")
    result["errors"].extend(f"{case.id()}: {trace.strip().splitlines()[-1]}" for case, trace in outcome.failures + outcome.errors)
    result["ok"] = not result["errors"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
