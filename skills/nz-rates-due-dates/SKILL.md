---
name: nz-rates-due-dates
description: "Find New Zealand council property rates instalment due dates for Hamilton City, Upper Hutt City and Tasman District. Shows the current July–June rating year and Upper Hutt invoice months. No individual bills, water rates, payment or penalties."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato,wellington,tasman"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Hamilton City, Upper Hutt City and Tasman District councils"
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
  thecolab.source_url: "https://hamilton.govt.nz/property-rates-and-building/rates/understandrates"
  thecolab.allowed_domains: "hamilton.govt.nz,www.upperhutt.govt.nz,www.tasman.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ council rates due dates

Look up one council's published property rates calendar. Run from this
folder. Full names such as `"Upper Hutt City Council"` also work.
Allow at least five seconds between Hamilton requests.

```bash
python3 scripts/cli.py hamilton
python3 scripts/cli.py upper-hutt --json
python3 scripts/cli.py tasman --json
```

- Quote the council, instalment number and local due date. Upper Hutt
  also publishes the month it sends each invoice. Tasman has separate
  penalty and water billing schedules outside this lookup.
- Cite the source URL, July–June rating year (`latest_data`), page
  update where known (Hamilton and Tasman) and UTC retrieval time. Dates are Pacific/Auckland.
  Only the current rating year is supported.
- Report `returned` out of `total` and name any `skipped` instalments
  when `partial` is true. Do not infer missing dates. Check the actual
  invoice for account terms, cutoff times and payment arrangements.
  For annual amounts at an address see `property-rates-nz`.

## Source rights

- [Hamilton](https://hamilton.govt.nz/terms-of-use) permits personal,
  informational and non-commercial use with source and copyright acknowledged.
- [Tasman](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use)
  permits personal non-commercial use with attribution and copyright
  acknowledgement. Reproduce accurately and avoid misleading, harmful
  or derogatory use.
- [Upper Hutt terms](https://www.upperhutt.govt.nz/site-footer/Sub-Footer-Links/Terms-and-conditions/Terms-and-conditions)
  allow personal, informational and non-commercial use of council-owned
  content only. Third-party and protected material is excluded.

[Hamilton robots.txt](https://hamilton.govt.nz/robots.txt) sets a five-second
crawl delay. Wait at least five seconds between Hamilton requests. Search
and AI input are allowed, training and fine-tuning are prohibited
(`search=yes, ai-train=no, ai-input=yes`). Named bots and HTTP clients
including python-requests, Wget and Scrapy are disallowed sitewide.

See [source notes](references/source-notes.md).
