import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CatalogueContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalogue = json.loads((ROOT / "skills.json").read_text(encoding="utf-8"))
        cls.records = cls.catalogue["skills"]

    def test_catalogue_covers_every_skill_once(self) -> None:
        folders = sorted(path.name for path in (ROOT / "skills").iterdir() if (path / "SKILL.md").is_file())
        names = [record["name"] for record in self.records]
        self.assertEqual(sorted(names), folders)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(self.catalogue["skill_count"], len(folders))

    def test_pack_membership_by_country_and_trust(self):
        manifests = {p.stem: json.loads(p.read_text()) for p in (ROOT / "packs").glob("*.json")}
        expected = {name: set() for name in manifests}
        for record in self.records:
            pack = record["pack"]
            if pack.endswith(("-public-data", "-commercial-web")):
                kind = pack.split("-", 1)[1]
                for country in record["country"].split(","):
                    expected[f"{country}-{kind}"].add(record["name"])
                self.assertEqual(record["data_class"], "public")
                self.assertFalse(record["writes"])
                if kind == "commercial-web":
                    self.assertIn(record["source_type"], {"commercial", "mixed"})
            else:
                expected[pack].add(record["name"])
        for name, manifest in manifests.items():
            self.assertEqual(manifest["skill_count"], len(expected[name]))
            self.assertEqual(sorted(manifest["skills"]), sorted(expected[name]))

    def test_browse_pages_are_bounded_and_cover_each_skill(self):
        pages = ROOT / "docs/browse"
        for page in pages.glob("*.md"):
            self.assertLess(page.stat().st_size, 100_000, page)
        qld = "\n".join(page.read_text().split("## Several regions")[0]
                        for page in pages.glob("au-qld*.md"))
        self.assertCountEqual(re.findall(r"^- \[([a-z0-9-]+)\]", qld, re.M),
                              [r["name"] for r in self.records if r["region"] == "qld"])
        self.assertIn("[au-lng-shipments]", qld)
        self.assertIn("[brisbane-bin-days]", qld)
        self.assertNotIn("[au-drakes]", qld)
        for record in self.records:
            self.assertIn("place", record)
            for country in record["country"].split(","):
                self.assertTrue((pages / f"{country}-{record['category']}.md").is_file())

    def test_default_public_pack_excludes_other_trust_classes_and_writes(self) -> None:
        public_manifest = json.loads((ROOT / "packs" / "nz-public-data.json").read_text(encoding="utf-8"))
        self.assertTrue(public_manifest["default"])
        by_name = {record["name"]: record for record in self.records}
        for name in public_manifest["skills"]:
            record = by_name[name]
            self.assertEqual(record["data_class"], "public")
            self.assertFalse(record["writes"])
            self.assertEqual(record["pack"], "nz-public-data")

    def test_specialised_packs_enforce_their_trust_boundaries(self) -> None:
        by_name = {record["name"]: record for record in self.records}
        manifests = {
            path.stem: json.loads(path.read_text(encoding="utf-8"))
            for path in (ROOT / "packs").glob("*.json")
        }
        for name in manifests["nz-personal-data"]["skills"]:
            record = by_name[name]
            self.assertEqual(record["data_class"], "personal")
            self.assertIn(record["auth"], {"personal-token", "mixed"})
        for name in manifests["thecolab-internal"]["skills"]:
            self.assertEqual(by_name[name]["data_class"], "internal")
        for name in manifests["artifact-tools"]["skills"]:
            record = by_name[name]
            self.assertTrue(record["writes"])
            self.assertIn("local_output", record)
        for name in manifests["paid-data-connectors"]["skills"]:
            self.assertEqual(by_name[name]["auth"], "paid-credential")
        for name in manifests["nz-commercial-web"]["skills"]:
            record = by_name[name]
            self.assertEqual(record["data_class"], "public")
            self.assertFalse(record["writes"])
            self.assertIn(record["source_type"], {"commercial", "mixed"})

    def test_public_profiles_are_capability_scoped_not_installable_pack_members(self) -> None:
        commercial = json.loads(
            (ROOT / "packs" / "nz-commercial-web.json").read_text(encoding="utf-8")
        )
        profiles = commercial["public_profiles"]
        self.assertEqual(commercial["public_profile_count"], len(profiles))
        self.assertEqual(
            set(profiles),
            {"newworld-nz", "paknsave-nz", "trademe-nz", "woolworths-nz"},
        )
        self.assertTrue(set(profiles).isdisjoint(commercial["skills"]))
        by_name = {record["name"]: record for record in self.records}
        personal = json.loads(
            (ROOT / "packs" / "nz-personal-data.json").read_text(encoding="utf-8")
        )
        for name, profile in profiles.items():
            self.assertIn(name, personal["skills"])
            self.assertEqual(by_name[name]["public_profile"], profile)
            self.assertEqual(profile["pack"], "nz-commercial-web")
            self.assertEqual(profile["auth"], "none")
            self.assertEqual(profile["data_class"], "public")
            self.assertFalse(profile["writes"])
            self.assertFalse(profile["browser"])
            self.assertTrue(profile["allowed_commands"])
            self.assertTrue(profile["allowed_domains"])


if __name__ == "__main__":
    unittest.main()
