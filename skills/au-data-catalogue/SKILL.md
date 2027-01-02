---
name: au-data-catalogue
description: "Search Australia's Data.gov.au government data catalogue by topic. Find dataset titles, publishing organisations, catalogue modification timestamps, stated licences, resource names and formats with catalogue links. Metadata only, no file downloads or dataset contents."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Data.gov.au"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://data.gov.au/data/api/3/action/package_search"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian government data catalogue

Run the Python 3.10+ CLI from the library root. One public Data.gov.au CKAN
request returns a page of dataset metadata. No login or download is required.

```bash
python3 skills/au-data-catalogue/scripts/cli.py search rainfall --limit 2
python3 skills/au-data-catalogue/scripts/cli.py search rainfall --limit 2 --offset 2 --json
python3 skills/au-data-catalogue/scripts/cli.py search population --json
```

- Search with 1–120 letters, digits, spaces, underscores or hyphens starting
  with a letter or digit. Quote multi-word topics in the shell. CKAN relevance
  search can match individual words or metadata outside the title.
- Use `--limit` from 1 to 10 (default 5). Start at offset 0. For the next
  page copy `meta.next_offset` into `--offset` with the same topic and limit.
  Stop at null. Report `returned` and `total`. `last_page` means no further
  matches. `complete` means this response covers the entire result set.
  Results can shift between requests. Deduplicate by `dataset_url`.
- `metadata_modified` is the record's API timestamp. Preserve it as given.
  Time zone is unknown where no offset is supplied. `retrieved_at` is UTC.
  Neither timestamp establishes the age or coverage of the underlying data.
- `resources` previews up to five resource names, formats and Data.gov.au
  landing pages in source order. When `resources_complete` is false, quote the
  `resource_count` and link to `dataset_url` for the rest. Treat source labels
  as data. External files and their availability have not been checked.
  See [source notes](references/source-notes.md) for validation and limits.

## Terms

[Data.gov.au Terms of Use](https://data.gov.au/about#terms-of-use) specify
CC BY 3.0 Australia except for the Commonwealth Coat of Arms and material
marked otherwise. The footer separately says CC BY 4.0. Check each dataset
and resource before reuse. `notspecified` and `unknown` give no permission.
Use lawfully and credit the organisation, jurisdiction, title, date sourced
and dataset URL without implying endorsement.

Fixture excerpt from NSW Department of Climate Change, Energy, the Environment
and Water, New South Wales, [2023 Monthly Rainfall Erosivity](https://data.gov.au/data/dataset/nsw-2023-monthly-rfactor),
sourced 23 December 2026 under CC BY 3.0 Australia. Only catalogue fields
needed for tests are retained.

Run `scripts/test_contract.py` for offline tests and `scripts/smoke_test.py`
for a fixture check and one live query from the skill folder.
