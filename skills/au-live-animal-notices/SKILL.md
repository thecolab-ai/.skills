---
name: au-live-animal-notices
description: "Find Australian live animal and animal reproductive material export advisory notices by number or title. Read DAFF index sections, notice dates, links and the opening purpose paragraph of a numbered notice. Excludes import and market access notices, eligibility and regulatory advice."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "farming"
  thecolab.source_owner: "Department of Agriculture, Fisheries and Forestry"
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
  thecolab.source_url: "https://www.agriculture.gov.au/biosecurity-trade/export/controlled-goods/live-animals/advisory-notices"
  thecolab.allowed_domains: "www.agriculture.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Live animal export advisory notices

Search the [DAFF index](https://www.agriculture.gov.au/biosecurity-trade/export/controlled-goods/live-animals/advisory-notices)
from this directory. Read all three tables, match a case-insensitive title
substring or supply a full advisory number. A leading zero on the sequence is optional.
Copied dash variants are accepted.
Title searches allow variants of quotes, dashes, spacing and accents.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search ASEL --json
python3 scripts/cli.py --number 2026-14 --json
python3 scripts/cli.py --number 2020-06 --details --json
```

- Quote the section, title, number and linked notice. Give the publication
  date where printed. Only Latest notices has index dates. The other tables return
  null even when titles or numbers mention a year.
- With `--number`, add `--details` for the date printed on the linked notice
  (`details.published`) and `details.purpose_first_paragraph` when available.
  Credit the linked URL separately. The paragraph is an excerpt. Keep the
  notice date distinct from commencement dates and the index update.
- Include the page update with its Australian offset, UTC retrieval time,
  returned and total counts, skipped notices and any old snapshot warning.
- These tables omit some numbers and older notices. DAFF moves ongoing
  requirements onto other pages. A listing or missing match cannot establish
  current rules. Excludes market access notices and the separate archive.
  See [source notes](references/source-notes.md).

Department of Agriculture, Fisheries and Forestry. 2026.
[Live Animal Export Advisory Notices](https://www.agriculture.gov.au/biosecurity-trade/export/controlled-goods/live-animals/advisory-notices).
© Department of Agriculture, Fisheries and Forestry 2026. Selection and formatting
adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
[DAFF copyright](https://www.agriculture.gov.au/about/copyright) excludes
the Commonwealth Coat of Arms, department logo and material with separate
third-party restrictions or licence terms.

If a filter finds no match and any records were skipped, the command exits 6.
An advisory section without rows exits 6. Export conditions remain unknown.
