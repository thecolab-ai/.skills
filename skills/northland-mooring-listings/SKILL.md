---
name: northland-mooring-listings
description: "Search Northland, New Zealand moorings advertised for sale or rent by bay or mooring number. Get published prices, rental periods, vessel size and ad links from the council listings. No owner details, availability or suitability checks."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland"
  thecolab.category: "transport"
  thecolab.source_owner: "Northland Regional Council"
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
  thecolab.source_url: "https://www.nrc.govt.nz/maritime/moorings/moorings-for-sale-or-rent-listings/"
  thecolab.allowed_domains: "www.nrc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Northland mooring listings

Run from the skill folder with Python 3.10+ and network access. The site
refuses some cloud servers with HTTP 403. Run it from a home connection.

```bash
python3 scripts/cli.py --location "Mill Bay" --offer rent
python3 scripts/cli.py --number 2604 --json
```

Omit filters for the full default index. Combine a location substring
(case and macron insensitive), an exact mooring number and an offer of
`rent` or `sale`. Both filters on offer type include dual-purpose ads.
Each lookup checks all pages, up to 20, and reports `meta.total` for the
index and `meta.returned` for matches. Unmatched filters exit 2. An
index showing 0 listings exits 6, since the page has no notice to confirm it.

Keep the index scope with answers. Its default price range is NZ$0 to
NZ$100,000, all locations, ages and vessel lengths. The index has no ad
dates. Freshness, GST and availability are unknown. Retrieval is UTC.
Quote prices with rental periods or negotiation wording. A null price
field means that offer type is absent. Advertised vessel size in metres
and feet does not establish suitability. No owner details are fetched.

[Northland Regional Council](https://www.nrc.govt.nz/) holds copyright
unless otherwise stated. Under its [terms](https://www.nrc.govt.nz/terms-of-use/)
NZ government and local government agencies and non-commercial organisations
may reproduce material accurately in context. Commercial, business and
trade organisations require permission. When sharing, credit the source,
acknowledge copyright and include the council homepage as a live link.

See [source notes](references/source-notes.md). `scripts/provenance.py`
builds responses. `scripts/test_contract.py` runs offline and
`scripts/smoke_test.py` checks the live listing.

Council robots.txt excludes named crawlers and system folders. Its general rules allow these public listing pages.
