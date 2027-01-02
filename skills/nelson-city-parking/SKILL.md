---
name: nelson-city-parking
description: "Look up Nelson City Council CBD car park spaces, mobility counts, charging hours, time limits, market restrictions, reserved monthly parking, PayMyPark charges and pay-by-plate fees in New Zealand. No live vacancies or payment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "nelson"
  thecolab.place: "nelson"
  thecolab.category: "transport"
  thecolab.source_owner: "Nelson City Council"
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
  thecolab.source_url: "https://www.nelson.govt.nz/4infrastructure/3transport/parking/carparks-and-pay-by-plate-meters"
  thecolab.allowed_domains: "www.nelson.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Nelson city parking

Run from this directory. This site refuses most cloud servers, so run it from a home connection.
Allow at least seven seconds between requests per the [crawl delay](https://www.nelson.govt.nz/robots.txt).

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --park Montgomery
```

Search the detailed car parks by name fragment. Case, macrons, quotes and
dash variants are ignored. Both “carpark” and “car park” work. Include the
[source](https://www.nelson.govt.nz/4infrastructure/3transport/parking/carparks-and-pay-by-plate-meters),
UTC retrieval time and page modification date if known. Charges are NZD. Local hours
use Pacific/Auckland. The tariff start date and current availability are unknown.

- Report standard terms, holiday exceptions, card fee and site-specific notes together.
  A dated promotion may have expired. Never treat it as the usual allowance.
  The free hour FAQ mentions eight quarter-hours, inconsistent with one hour.
  Quote both rules without resolving the discrepancy.
- Counts follow table order. Do not assign multiple counts to particular entrances,
  add mobility parks to spaces, or treat capacity as vacancy. Check posted signs.
- Total counts detailed car park tables before filtering. Name any skipped tables
  when partial. An empty section returns a warning and keeps the meter rules.
  Omit `--park` when looking for other free areas or reserved monthly
  parking. Both lists are separate from the detailed tables. Preserve GST
  wording. Quote the council's app fees separately from meter charges.
  Excludes permits, paying for parking and linked documents.

[Council copyright](https://www.nelson.govt.nz/terms-conditions/copyright)
permits viewing, individual printouts and a single download for personal
non-commercial use. Reproduction or modification requires prior written consent.
[Terms](https://www.nelson.govt.nz/terms-conditions) disclaim accuracy after
publication. MIT covers the code. See [source notes](references/source-notes.md).
