---
name: auckland-moorings
description: "Search Auckland, New Zealand moorings advertised for sale or rent by bay or mooring number. Return asking price text, licence limits, chart datum, inspection and listing dates. No availability check, coordinates or owner contacts."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "auckland"
  thecolab.place: "auckland"
  thecolab.category: "transport"
  thecolab.source_owner: "Auckland Transport"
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
  thecolab.source_url: "https://at.govt.nz/maritime-safety/moorings/moorings-for-sale-or-rent"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland mooring advertisements

For personal, non-commercial use. From this folder with Python 3.10+ run
`scripts/cli.py` against the [Auckland listings](https://at.govt.nz/maritime-safety/moorings/moorings-for-sale-or-rent).
Auckland Council manages the service hosted on Auckland Transport's site.

```bash
python3 scripts/cli.py search --area Bayswater
python3 scripts/cli.py search --number WO012 --json
```

Omit both filters to list all ads. Search part of an area heading or location
ignoring case and macrons. Numbers match exactly apart from case. Preserve
leading zeros. Explicitly empty areas also match the place named in the
source’s no-listings message. Other misses in populated listings are errors. The whole list is on one page.
`total` counts matches and `total_listed` counts all ads. On partial
results report `skipped_count` and `skipped_ads` with the note.

**Availability is unknown.** Listings can be years old. Quote the advertised
heading and price together, even if they conflict. Retain the NZD amounts,
time basis, negotiability and licence wording. Quote `chart_datum` as printed.
Do not infer missing units or use it to calculate clearance. Missing fields
are null.
`meta.latest_data` is the page modification date. Listing and inspection
dates are separate NZ calendar dates. Retrieval is UTC. Excludes contact
details, descriptions, comments, map, coordinates and suitability judgements.
See [source notes](references/source-notes.md).

[AT website terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use)
limit access to personal and domestic purposes and authorised business
with AT. Under the [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement),
credit Auckland Transport and acknowledge copyright, reproduce accurately
and avoid derogatory or misleading use. Personal downloads are limited to
one copy for non-commercial use. Marks require permission.

`scripts/provenance.py` builds envelopes. Use `scripts/test_contract.py`
offline and `scripts/smoke_test.py` for fixture and live checks.
