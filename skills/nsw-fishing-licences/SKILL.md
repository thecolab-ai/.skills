---
name: nsw-fishing-licences
description: "Check New South Wales recreational fishing licence fees by duration, proof of payment, exemptions, card exclusions and Tweed concession waters. No eligibility decisions or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "NSW Government"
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
  thecolab.source_url: "https://www.nsw.gov.au/regional-and-primary-industries/fishing/recreational-fishing-fee"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW recreational fishing licence fees

Read [fishing fees](https://www.nsw.gov.au/regional-and-primary-industries/fishing/recreational-fishing-fee) and [exemptions](https://www.nsw.gov.au/regional-and-primary-industries/fishing/recreational-fishing-fee/exemptions). Omit the topic for both pages.

```bash
python3 skills/nsw-fishing-licences/scripts/cli.py fees
python3 skills/nsw-fishing-licences/scripts/cli.py exemptions --json
python3 skills/nsw-fishing-licences/scripts/cli.py --json
```

- Quote the period and AUD amount in `fees_aud` together. The replacement card charge appears separately in the receipt section. Preserve the differences between short and long licence receipt options.
- Read the exemption sections in order, including card exclusions, proof requirements and charter conditions. Keep the Tweed conditions with the complete boundary list and link to the source map on the exemptions page. No location tests, eligibility decisions, discount calculations or licence transactions.
- Give each source URL, page modification date (NSW local, Australia/Sydney), any warning and the UTC retrieval time. No separate effective dates are published. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [NSW copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) with exceptions including government marks and third-party material. Fee and exemption sections are extracted and reformatted.
