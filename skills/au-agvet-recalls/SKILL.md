---
name: au-agvet-recalls
description: "Look up Australia's APVMA recalls for a veterinary medicine, farm chemical, herbicide or pesticide by product name or registration number. Returns the published label and batch text, dates and notice links for personal non-commercial use. Excludes archived recalls, human medicines, safety and clearance decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Australian Pesticides and Veterinary Medicines Authority"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.apvma.gov.au/regulation/recalls/agvet-chemical-recalls"
  thecolab.allowed_domains: "www.apvma.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian farm chemical and veterinary medicine recalls

Use the [APVMA recall index](https://www.apvma.gov.au/regulation/recalls/agvet-chemical-recalls)
for personal, non-commercial lookups. Read one page from this folder.

```sh
python3 scripts/cli.py --product Tribrissen
python3 scripts/cli.py --number 66364 --json
python3 scripts/cli.py --json
```

- Search the printed product column by case-insensitive substring or match
  an exact numeric registration or permit number. Omit both for the whole
  index. A number can have multiple notices. Some entries list a company
  with N/A identifiers. Archives linked under Past recalls are excluded.
  Searches tolerate accents, quote and dash variants, omitted ® and *
  markers and a missing space before “spp”. Preserve the printed name.
- Quote each matched notice URL with its product, date, registration or
  permit, label and **complete** batch text. Preserve leading zeroes, ranges,
  repeated codes, appendix references and asterisks. APVMA uses an asterisk
  for a compulsory notice. Include the batch cell's `appendix_url` when
  present. Check the linked notice for scope and meaning.
  No batch matching, classification or advice is provided.
- Give the table years, review date and UTC retrieval time. The same URL
  can serve different snapshots. A successful fetch may lack newer notices.
  Publication dates are calendar dates as printed. A malformed date has a null
  `published` value. Quote `date_as_printed` with that uncertainty.
  `meta.total` counts all listed rows, `returned` counts matches.
- Report partial coverage even on a filtered lookup. Give the skipped
  products, year headings and positions. A skipped row may also match.
- A missing result or an unavailable index leaves recall status unknown.
  Neither the index nor a single notice establishes current safety.
  The site can challenge cloud connections. Try from home if blocked.

© Australian Pesticides and Veterinary Medicines Authority. No open licence
mark was found on the index. [APVMA default terms](https://www.apvma.gov.au/contact-us/copyright)
allow download and personal non-commercial use only. No other copying,
alteration or supply to others. Retain all copyright statements and logos.
See [source notes](references/source-notes.md).

If a filter finds no match and any records were skipped, the command exits 6.
An intact year table with no rows is reported in the notice. Other years remain searchable. Recall status remains unknown.
