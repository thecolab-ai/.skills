---
name: tas-fish-stocking
description: "Look up freshwater fish stocking records by lake, lagoon or river in Tasmania, Australia. Returns one page of dated releases with species, fish count, weight in grams, type and origin. No estimates of current fish populations or fishing advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "tas"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Inland Fisheries Service"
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
  thecolab.source_url: "https://www.ifs.tas.gov.au/fisheries/stocking/"
  thecolab.allowed_domains: "www.ifs.tas.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tasmanian fish stocking records

Look up releases in the [Inland Fisheries Service stocking database](https://www.ifs.tas.gov.au/fisheries/stocking/). Omit `--water` for statewide records or supply the exact water name from the database, ignoring case. Use `--page` for one numbered page, starting at 1 with the newest records.

```bash
python3 skills/tas-fish-stocking/scripts/cli.py --json
python3 skills/tas-fish-stocking/scripts/cli.py --water 'Penstock Lagoon' --page 2
python3 skills/tas-fish-stocking/scripts/cli.py --water 'Big Lagoon (Bruny Island)' --json
```

These are historical releases, sometimes years apart. Retain each entry separately, including multiple releases on one day. Dates are Tasmania calendar dates (Australia/Hobart). `fish_count` is the recorded number of fish. `weight_g` is the printed weight in grams as text. No biomass calculation or estimate of surviving fish. Nulls mean unpublished values.

With `--json`, report the source URL, publisher, retrieval time in UTC, page number, `total_pages` and `returned` from `meta` alongside `results`. `latest_data` is the newest event on this page. For multi-page histories `paging_complete` is false and `total_records` is unknown even on the last page. `next_page` is null at the end. See [source notes](references/source-notes.md).

© Tasmanian Government. The [copyright notice](https://www.tas.gov.au/codi) permits non-commercial download, printing and reproduction acknowledging the owner and source location. Other uses require permission unless separately authorised.
