#!/usr/bin/env python3
"""Offline checks of the gravel consent search, against trimmed real records."""
import copy
import sys
from unittest.mock import patch

import cli
import testkit
from testkit import FakeServer, SkillCase

SAMPLE = testkit.fixture()


def server(sample=SAMPLE, **kw):
    return FakeServer({f"/MapServer/{n}": copy.deepcopy(sample[shape]) for shape, n in cli.LAYERS.items()},
                      keep=lambda row, query: not query.get("geometry", "").startswith("174"), **kw)


def changed(number, **values):
    sample = copy.deepcopy(SAMPLE)
    for shape in sample.values():
        for row in shape["features"]:
            if row["attributes"]["ConsentNo"] == number:
                row["attributes"].update(values)
    return sample


class Checks(SkillCase):
    def setUp(self):
        clock = patch.object(cli, "today", return_value="2026-12-30")
        clock.start()
        self.addCleanup(clock.stop)

    def consents(self, *argv, **kw):
        return self.ask(cli.main, server(**kw), "consents", *argv)

    def test_active_consent_past_its_digging_date(self):
        data = self.consents("--consent", "crc231354")
        self.assertEqual(len(data["results"]), 1)
        r = data["results"][0]
        self.assertEqual((r["consent_status"], r["commenced"], r["expires"], r["cease_excavation"], r["max_site_volume_per_year"], r["max_volume_over_consent_life"]),
                         ("Issued - Active", "2022-07-21", "2027-12-31", "2026-12-21", 10000, 50000))
        self.assertEqual((sorted(r["mapped_as"]), r["mapped_shapes"], r["districts"]), (["area", "point"], 2, ["Selwyn District", "Waimakariri District"]))
        self.assertTrue(r["consent_url"].startswith("https://") and r["consent_url"].endswith("/data/consent-search/consentdetails/CRC231354"))
        self.assertLess(r["latitude"], -43)
        self.assertIn("date to stop digging has passed: CRC231354", data["meta"]["notes"][0])

    def test_sites_of_one_consent_stay_apart(self):
        data = self.consents("--consent", "140869")
        self.assertEqual({r["site"]: r["max_site_volume_per_year"] for r in data["results"]},
                         {"Hanmer River Site A": 500, "Hanmer River Site B": 500, "Percival River Site A": 5000, "Percival River B": 400, "Dog Stream A": 400, "Dog Stream B": 2000})
        self.assertEqual((data["meta"]["matched"], data["meta"]["consents_matched"]), (6, 1))

    def test_blank_volumes_are_not_zero(self):
        r = self.consents("--consent", "CRC971678")["results"][0]
        self.assertEqual([r[k] for k in cli.VOLUMES], [None, None, None])
        self.assertIn("volume limits: not given", self.plain(cli.main, server(), "consents", "--consent", "CRC971678"))
        minus = self.consents("--consent", "CRC971678", sample=changed("CRC971678", MaxSiteVolumePerYear=-1))["results"][0]
        self.assertIsNone(minus["max_site_volume_per_year"])

    def test_filters(self):
        every = self.consents("--limit", "100")
        self.assertEqual(every["meta"]["latest_data"], "2026-12-21")
        self.assertEqual(every["results"][0]["consent"], "CRC272697")
        hinds = self.consents("--river", "hinds")["results"]
        self.assertEqual({r["consent"] for r in hinds}, {"CRC272697"})
        selwyn = self.consents("--district", "selwyn")["results"]
        self.assertIn("CRC231354", {r["consent"] for r in selwyn})
        self.assertTrue(all("Selwyn District" in r["districts"] for r in selwyn))

    def test_catchment_matches_come_last_and_are_marked(self):
        data = self.consents("--river", "Waimakariri")
        self.assertEqual([(r["consent"], r["matched_by_catchment_only"]) for r in data["results"]], [("CRC231354", False), ("CRC272696", True)])
        self.assertIn("1 of the 2 matching sites do not name it", " ".join(data["meta"]["notes"]))
        self.assertIn("matches by catchment: Waimakariri Water Race", self.plain(cli.main, server(), "consents", "--river", "Waimakariri"))

    def test_status(self):
        for option, wanted in cli.STATUSES.items():
            found = self.consents("--status", option)
            self.assertTrue(found["results"], option)
            self.assertEqual({r["consent_status"] for r in found["results"]}, {wanted})
        self.assertIn("not a current right to dig: CRC272175", " ".join(self.consents("--status", "application")["meta"]["notes"]))

    def test_dates_out_of_order(self):
        self.assertIn("one of them is wrong: CRC173153", " ".join(self.consents("--consent", "CRC173153")["meta"]["notes"]))

    def test_nothing_found_is_an_answer(self):
        for argv in (["--river", "zzz"], ["--consent", "CRC999999"], ["--lat", "-36.85", "--lon", "174.76"]):
            data = self.consents(*argv)
            self.assertEqual((data["results"], data["meta"]["matched"], data["meta"]["partial"]), ([], 0, False))
            self.assertIn("does not show that nobody may take gravel", data["meta"]["notes"][0])

    def test_bad_input(self):
        self.assertIn("Selwyn District", self.ask(cli.main, server(), "consents", "--district", "Otago", code=2)["error"]["message"])
        for argv in (["--consent", "gravel"], ["--river", "!"], ["--status", "expired"], ["--limit", "0"], ["--offset", "90"], ["--lat", "-43"],
                     ["--district", "Selwyn", "--lat", "-43", "--lon", "172"]):
            self.ask(cli.main, server(), "consents", *argv, code=2)

    def test_holders_are_never_asked_for(self):
        fake = server()
        self.ask(cli.main, fake, "consents")
        self.assertFalse(any(name in str(fake.asked) for name in ("HolderName", "ECNumber", "Comments")))

    def test_odd_and_changed_records(self):
        data = self.consents("--limit", "100", sample=changed("CRC272697", ConsentStatus="Surrendered"))
        self.assertEqual((data["meta"]["skipped_count"], data["meta"]["partial"]), (1, True))
        self.assertIn("CRC272697", data["meta"]["skipped"][0]["record"])
        sample = copy.deepcopy(SAMPLE)
        sample["area"]["layer"]["fields"].pop()
        self.ask(cli.main, server(sample), "consents", code=6)
        sample = copy.deepcopy(SAMPLE)
        sample["point"]["features"] = []
        self.assertTrue(self.consents(sample=sample)["results"])
        sample["area"]["features"] = []
        self.assertEqual(self.consents(sample=sample)["results"], [])

    def test_pages_and_short_counts(self):
        whole = self.consents("--limit", "100")["results"]
        self.assertEqual(self.consents("--limit", "100", page=3)["results"], whole)
        self.assertTrue(self.consents("--limit", "100", count=50)["meta"]["partial"])

    def test_one_unusable_layer(self):
        sample = copy.deepcopy(SAMPLE)
        sample["point"]["features"] = [{"attributes": {"OBJECTID": 3}}]
        data = self.consents(sample=sample)
        self.assertTrue(data["results"])
        self.assertTrue(data["meta"]["partial"])
        sample["area"]["features"] = []
        self.ask(cli.main, server(sample), "consents", code=6)

    def test_zero_volume_is_an_interpretation(self):
        data = self.consents("--consent", "CRC971678")
        self.assertIn("treated as missing", " ".join(data["meta"]["notes"]))

    def test_outages(self):
        self.outages(cli.main, "consents")


if __name__ == "__main__":
    raise SystemExit(testkit.contract(sys.modules[__name__]))
