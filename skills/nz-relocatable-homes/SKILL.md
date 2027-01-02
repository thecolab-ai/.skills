---
name: nz-relocatable-homes
description: "Look up New Zealand houses for removal advertised by Waikato Building Relocators, asking or starting prices, bedrooms, bathrooms and floor areas. No confirmed availability, land or transport quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Waikato Building Relocators"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.waikatobr.co.nz/buy-a-home/"
  thecolab.allowed_domains: "www.waikatobr.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ houses for removal

Read [Waikato Building Relocators’ advertised stock](https://www.waikatobr.co.nz/buy-a-home/).
Run from the library root. Omit `--json` for text.

```sh
python3 skills/nz-relocatable-homes/scripts/cli.py --json
python3 skills/nz-relocatable-homes/scripts/cli.py --title Package --json
python3 skills/nz-relocatable-homes/scripts/cli.py --bedrooms 3 --bathrooms 1 --max-price 100000 --json
```

Filters combine. The title fragment ignores case, accents, quotes and dash
style. Bedrooms match any count in the advertised range. Bathrooms match
exactly. The maximum applies to the listed asking or starting amount in
whole NZD, including the limit. A starting price may be for a different
size in the range. Report the source label
with every NZD amount. `from_price` means a starting price. Bedroom counts
and floor areas (m²) are strings to retain ranges. Keep the general separate
quote terms, the page URL and UTC retrieval time with the answer.
A package title alone does not establish inclusions. GST treatment, land,
specific transport costs and availability are unknown. Detail links
can expire and are never fetched. No date or independent total is published.
Counts cover visible listings on this single page. If `partial` is true,
report `skipped_count` and the card names in `skipped`. The total includes
these cards. An unmatched filter exits 2 on a verified page and 6 if any
cards were skipped.

No open licence or separate usage terms found on the [site](https://www.waikatobr.co.nz/)
or in its [sitemap](https://www.waikatobr.co.nz/sitemap.xml). Credit Waikato
Building Relocators and check permission before reuse. No photos, contact
details or linked listing content. See [source notes](references/source-notes.md).

A stock section with no home cards exits 6. Availability remains unknown.
