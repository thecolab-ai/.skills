---
name: nz-on-air-funding
description: "Search NZ On Air funding decisions in New Zealand by title, producer or artist keyword. Returns amounts, months and platform when listed. Excludes platform searches, applications, eligibility and payment records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "culture"
  thecolab.source_owner: "NZ On Air"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.nzonair.govt.nz/search/?search_type=decisions"
  thecolab.allowed_domains: "www.nzonair.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ On Air funding decisions

Run from the skill folder. Omit the query to see the database in descending
source date order. Quote multi-word search terms.

```bash
python3 scripts/cli.py search --json
python3 scripts/cli.py search "Shortland Street" --json
python3 scripts/cli.py search TVNZ
python3 scripts/cli.py search RNZ --page 2 --json
```

Search uses the [NZ On Air decisions database](https://www.nzonair.govt.nz/search/?search_type=decisions).
The site chooses matches. Platform is a result field only. Searching for TVNZ 2
can miss a decision that lists TVNZ 2 as its primary platform. Never use these
matches for a platform total. Similar titles can cover different series. Check the returned title,
company and platform. Missing fields are unknown. Do not equate production
company with payee or interpret an absent match as zero funding.

- Amounts are NZ dollars per decision. Episodes and durations retain source units.
- `month` is the published Date field, precise to a New Zealand calendar month.
  Flag `future_dated` rows explicitly. The source can list future months.
  These dates establish neither publication time nor actual payment.
  `meta.latest_data` is the newest month on this page. Retrieval is UTC.
- One request returns up to 20 results. Start at page 1, check `total` and
  follow `next_page` until null. Only a single-page response has `complete=true`.
  Report partial coverage when stopping early or if the total changes.
- Exit 2 means invalid input, no matches or a missing page. Codes 4, 5 and 6
  indicate a block or rate limit, unavailability and a changed page respectively.

Credit **© NZ On Air** and cite the source URL.
[Copyright and terms of use](https://www.nzonair.govt.nz/copyright-and-terms-use/)
permit free accurate reproduction with source and copyright acknowledgement.
Avoid derogatory use and misleading context. Producer photos and videos are
excluded.

See [source notes](references/source-notes.md) for parsing details.
`scripts/provenance.py` provides JSON envelopes. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live query.
