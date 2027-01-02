---
name: nz-property-brokers
description: "Find residential rentals advertised by Property Brokers in New Zealand by region, with displayed addresses, weekly NZD rents, bedroom, bathroom and garage counts and listing links. Covers only this agency. No confirmed availability, rental applications or market averages."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Property Brokers"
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
  thecolab.source_url: "https://www.propertybrokers.co.nz/property/residential/rent"
  thecolab.allowed_domains: "www.propertybrokers.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Property Brokers NZ residential rentals

Use [Property Brokers](https://www.propertybrokers.co.nz/property/residential/rent) for its advertised residential rentals only. The [terms of use](https://www.propertybrokers.co.nz/termsofuse) permit personal, non-commercial use only unless explicitly authorised.

```bash
python3 skills/nz-property-brokers/scripts/cli.py --json
python3 skills/nz-property-brokers/scripts/cli.py --region otago --json
python3 skills/nz-property-brokers/scripts/cli.py --region waikato --page 2 --json
```

- Omit `--json` for text. Use `--help` for the site's region slugs. Quote `'nelson-&-tasman'`. These are agency regions and may differ from council boundaries.
- The site normally displays 15 adverts per page. Report `meta.returned` of `meta.total`, the region and the page. Follow `next_page` with the same region until null. `paging_complete` indicates the last page. Only `complete` means this response covers all matches. Listings and totals can change between requests.
- If `partial` is true, report the site's total as unverified, quote the count warnings and identify skipped cards. Even the final page may be partial.
- Give rent in NZD per week and link to each advert. Preserve the displayed address including any ellipsis (`shortened`). Never infer missing details from the URL. Missing room or garage counts are unknown.
- Listing cards have no posting or update date. Use the UTC retrieval time, and treat freshness and availability as unknown. Do not infer a tenancy, an available date, a bond or a local market rate.
- Errors including unverified empty pages give no results. An explicit no-match message for the requested region succeeds with zero regional results. A later page returning HTTP 404 exits 2. National fallback results are excluded. Other warnings and unverified pages exit 6.

See [source notes](references/source-notes.md) for parsing and checks.
