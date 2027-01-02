---
name: acvm-register-nz
description: "Check New Zealand's ACVM register of animal medicines and farm chemicals. Is this drench, pour-on, vaccine, antibiotic, weedkiller, fungicide or possum bait registered, what is in it, who sells it, and what does its official label say about withholding periods for meat, milk, crops or grazing? Quotes the approved label and links to it. Not for human medicines, EPA hazard approvals, prices, dose advice or residue limits."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Ministry for Primary Industries"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "high"
  thecolab.cache_ttl: "until the register's next update"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://eatsafe.nzfsa.govt.nz/web/public/acvm-register"
  thecolab.allowed_domains: "eatsafe.nzfsa.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACVM register

Run `scripts/cli.py`. Add `--json` for the full record with source links and dates.

```bash
python3 scripts/cli.py search dectomax                 # trade name, company or registration number
python3 scripts/cli.py ingredient clopyralid --limit 5 # every product with an active ingredient
python3 scripts/cli.py product P007250                 # status, ingredients, conditions, documents
python3 scripts/cli.py label A006199                   # withholding text quoted from the approved label
python3 scripts/cli.py label A006199 --find related    # slaughter, milk discard, grazing, harvest lines
python3 scripts/cli.py label P007250 --find "rate"     # any other words on the label
python3 scripts/cli.py recent --days 14                # newly registered products
python3 scripts/cli.py cancelled                       # cancelled in the last year
```

The registration number is printed on the pack as "ACVM No." and starts with A (animal medicine), P (farm chemical) or V (vertebrate poison). Farmers say "drench" and "pour-on"; the register says Endoparasiticide and Ectoparasiticide. `search X --type Endoparasiticide` filters by type.

## Withholding periods: get this right

A wrong withholding period puts residues in food.

1. Run `label REGNO`. Give the user the quoted lines word for word, the document name with its date, and the `label_url`. Do not shorten, average, convert or pick one figure.
2. `not found on the label` means the tool could not find or read it. Say that and give the link. Never say "no withholding period" unless the quoted label itself says so.
3. `quoted from part of the label` means some text could not be read or may not be visible, so other periods may be missing. `[GAP: ...]` in a quote stands for a line or column that is clipped, covered (often by MPI's own approval stamp), overprinted, faint or the colour of its background. Repeat the gap, never fill it, and send the user to the `label_url`. `unreadable_pages` says where. `pages_with_pictures` lists pages with a picture big enough to hold a few words, which can be just a logo: check those pages in the PDF, because words in pictures are never searched. `meta.complete` is false if any listed label was not read in full or has such a picture; the command fails if none could be read.
4. ` | ` separates columns or table cells. When `side_by_side_text` is true, neighbouring text may be mixed in: check the PDF.
5. `label_continues` means the quote stopped part-way down. Use `--lines 40` for more.
6. One label can carry several periods by species, crop, meat or milk, and use. Off-label use has no period on the label; a vet must set it.
7. If several labels are listed, ask which pack the user has.

## Limits

- The register covers products registered under the ACVM Act. Some products are exempt from registration, so "no match" is not proof that a product is illegal.
- The pack in the user's hand may be older than the approved label.
- Registrant names are shown as the public register prints them. Addresses are not returned.
- Check `latest_data` for the register's own update time. A warning appears after 7 days without an update.

Terms: MPI publishes under CC BY 4.0 unless stated otherwise. Label wording may belong to the company, so quote short passages and link. Details, field meanings and PDF limits are in [source notes](references/source-notes.md). Tests: `scripts/test_contract.py` and `scripts/smoke_test.py`.
