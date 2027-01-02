---
name: au-charity-register
description: "Search Australian registered charities by legal name keywords or ABN in the ACNC weekly dataset. Returns registration and establishment dates, charity size and reported operating states. Does not verify current status, revocation or tax deductibility."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "community-and-support"
  thecolab.source_owner: "Australian Charities and Not-for-profits Commission"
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
  thecolab.source_url: "https://data.gov.au/data/dataset/acnc-register"
  thecolab.allowed_domains: "data.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian registered charities

Use the Python CLI in `scripts/cli.py` for one read-only page from the
[ACNC register dataset](https://data.gov.au/data/dataset/acnc-register).

```bash
python3 skills/au-charity-register/scripts/cli.py --abn '50 169 561 394' --json
python3 skills/au-charity-register/scripts/cli.py --name "vision australia" --limit 2
python3 skills/au-charity-register/scripts/cli.py --name "vision australia" --limit 2 --offset 2 --json
```

- Choose an exact 11-digit ABN or CKAN full-text keywords for the legal name.
  Name results can include multiple organisations. Check ABNs before attributing
  details. Trading names, addresses and responsible persons are outside this lookup.
- Report that the charity appears in the dated registered charity subset.
  Include the CSV update time. Registration date is the effective ACNC date,
  which can be years after establishment. Size comes from the latest submitted
  Annual Information Statement. `Y` indicates reported operations. Null or
  `?` leaves the field unknown.
- The ACNC can withhold fields or entire records. Newly withheld details may
  remain until the next weekly update. Avoid republishing withheld details.
  No match is an error and leaves registration unknown. For up-to-date entries
  see the [ACNC Charity Register](https://www.acnc.gov.au/charity).
- `--json` returns `results` and `meta`. Give the total and say when a page
  is partial. Pass `next_offset` as `--offset` until null. Keep `--limit`
  (1–50, default 10) and the query unchanged. Check the CSV timestamp
  between pages because a weekly refresh can change ordering.

Credit the Australian Charities and Not-for-profits Commission under
[Creative Commons Attribution 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Link the dataset and licence, and identify filtering, renamed fields and date
normalisation. See [source notes](references/source-notes.md) for field meanings and timing.
