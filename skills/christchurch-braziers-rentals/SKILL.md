---
name: christchurch-braziers-rentals
description: "Search Braziers residential rentals in Christchurch, New Zealand by address, suburb, title or exact bedroom count. Returns advertised amounts, bathrooms and listing links. Rent period and availability unconfirmed."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury"
  thecolab.place: "christchurch"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Braziers"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://braziers.co.nz/for-renters/properties-for-rent/"
  thecolab.allowed_domains: "braziers.co.nz,www.sitemaps.org"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Braziers rentals in Christchurch

From this folder, list the directory or filter locally by case-insensitive
substring in address, title or BAZ reference and exact bedroom count.
Search accepts both St Albans and St. Albans, unit numbers like 6/510 or
6-510, and references like BAZ 1081 or BAZ1081. Quote the original address.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search Barbadoes --bedrooms 2
python3 scripts/cli.py --search room --json
```

Include the listing title and link when quoting the advertised dollar amount.
Braziers lists individual rooms alongside homes. The substring `room` also
matches `bedroom`. The cards omit the rent period. Leave it unknown even
when a weekly price seems likely. Availability and lease dates are unverified.

Report the returned and total counts, skipped cards and partial warnings.
Page modification times from the property sitemap are in UTC. They tell
you when pages changed, and cannot confirm the homes are still for rent.
There is no application, enquiry or booking support.

The [directory](https://braziers.co.nz/for-renters/properties-for-rent/)
credits © Braziers 2025. Its [privacy policy](https://braziers.co.nz/privacy-policy/)
covers personal information. No open licence or commercial reuse grant found.
Check reuse rights with Braziers. See [source notes](references/source-notes.md).

Matching zero counts and no listings return an empty result without a sitemap request. A filter miss on a populated list exits 2.
