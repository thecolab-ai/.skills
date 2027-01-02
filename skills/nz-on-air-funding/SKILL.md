---
name: nz-on-air-funding
description: "Search NZ On Air funding decisions in New Zealand by title, producer or artist keyword. Returns amounts, months, platform and synopsis when listed. Excludes platform searches, applications, eligibility and payment records."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "events-arts-and-media"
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
  thecolab.last_verified: "2026-12-27"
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
Symbol-only searches use the original query once. Different symbols can
return the same broad list. Check each decision for a literal match.

- The site can return different decisions for `Reo Maori` and `Reo Māori`.
  Page 1 tries alternate spellings only after a confirmed empty search.
  `queries_tried` lists the attempts. Use `search_query` for subsequent pages.
  For broader coverage, search `alternate_queries` separately. Report each
  spelling's count separately because decisions can overlap.
- Amounts are NZ dollars per decision. Episodes and durations retain source units.
  Use the optional `synopsis` to distinguish productions with similar titles.
- `month` is the published Date field, precise to a New Zealand calendar month.
  Flag `future_dated` rows explicitly. The source can list future months.
  These dates establish neither publication time nor actual payment.
  Some decisions omit the date. Both `month` and `future_dated` are then null.
  Do not infer the decision month from the title. `meta.latest_data` is the newest
  verified month on the page, omitted if none are dated. Retrieval is UTC.
- One page returns up to 20 results. Start at page 1, check `total` and
  follow `next_page` until null. Only a single page with no skipped cards
  has `complete=true`. When `partial` is true, report `skipped_count` and
  the page positions and titles in `skipped`.
  Report partial coverage when stopping early or if the total changes.
- Exit 2 means invalid input or a missing page. Codes 4, 5 and 6
  indicate a block or rate limit, unavailability and a changed page respectively.

Credit **© NZ On Air** and cite the source URL.
[Copyright and terms of use](https://www.nzonair.govt.nz/copyright-and-terms-use/)
permit free accurate reproduction with source and copyright acknowledgement.
Avoid derogatory use and misleading context. Producer photos and videos are
excluded.

See [source notes](references/source-notes.md) for parsing details.
`scripts/provenance.py` provides JSON envelopes. Run `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for one live query.

An empty result exits 0 only after the site confirms no matches for each attempted spelling on page one. Funding status remains unknown.
