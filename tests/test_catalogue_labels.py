import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from catalogue_labels import check_labels
from propose_labels import propose, rewrite


class LabelTests(unittest.TestCase):
    def test_invalid_labels(self):
        for country, region, place, category, pack in [
            ("", "national", None, "transport", "nz-public-data"),
            ("nz", "qld", None, "transport", "nz-public-data"),
            ("au", "qld,waikato", None, "transport", "au-public-data"),
            ("nz,au", "qld", None, "transport", "nz-public-data"),
            ("au", "vic,vic", None, "transport", "au-public-data"),
            ("global", "national", None, "tools", "artifact-tools"),
            ("nz", "none", None, "transport", "nz-public-data"),
            ("nz", "national", "auckland", "transport", "nz-public-data"),
            ("au", "vic", "brisbane", "transport", "au-public-data"),
            ("au", "qld", "unknown", "transport", "au-public-data"),
            ("au", "qld", None, "retail", "au-public-data"),
            ("au", "qld", None, "transport", "nz-public-data"),
        ]:
            with self.subTest(country=country, region=region, place=place), self.assertRaises(ValueError):
                check_labels(country, region, place, category, pack)

    def test_proposal_uses_scope_and_source(self):
        def proposal(name, desc, domain):
            return propose(name, desc, {
                "thecolab.category": "transport", "thecolab.source_owner": "Transit",
                "thecolab.pack": "nz-public-data", "thecolab.allowed_domains": domain,
                "thecolab.source_url": "https://" + domain,
            })[0]

        au = proposal("bus-routes", "Find routes in Brisbane.", "data.gov.au")
        self.assertEqual((au["region"], au["place"], au["pack"]), ("qld", "brisbane", "au-public-data"))
        nz = proposal("act-fees", "Fees under New Zealand transport law.", "example.govt.nz")
        self.assertEqual((nz["country"], nz["region"]), ("nz", "national"))
        raw = b'---\r\nmetadata:\r\n  thecolab.category: old\r\n  thecolab.pack: "nz-public-data"\r\n---\r\ntext'
        self.assertEqual(rewrite(raw, au).replace(b"\r\n", b"").count(b"\n"), 0)
