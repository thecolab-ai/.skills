---
name: auckland-event-transport
description: "Check Auckland Transport event ticket travel inclusions, standard fares notices, event dates, times and venues in Auckland, New Zealand. Search by event or venue. Index only, no travel windows, trip planning or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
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
  thecolab.source_url: "https://at.govt.nz/bus-train-ferry/event-transport"
  thecolab.allowed_domains: "at.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Auckland Event Transport

Read [AT's event index](https://at.govt.nz/bus-train-ferry/event-transport)
from this folder.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py "Auckland FC"
python3 scripts/cli.py "Spark Arena" --json
```

Search a name, venue or address by substring. Omit the query for all
event cards. A missing match on a populated page is an error. Examples depend on current listings.
Report the event date, time wording and travel notice together. Include the
detail link for any ticket, mode, proof and time restrictions. Never infer
free travel, eligibility, the travel window or a return service from a card.

- Dates and times are Pacific/Auckland. Keep gate times and multi-day titles
  intact. A listed date can be the start of a series. Exclude cards flagged
  `listed_date_passed` from future starts. Highlight `title_year_conflict`
  and verify with the operator before relying on conflicting dates.
- Include the index update date and UTC retrieval time. `listed` counts all
  event cards, `total` counts matches. All batches are in one page.
  Report `skipped_count` and `skipped_events` on partial results. The
  optional `venue_guide` links to AT’s matching venue page. Use the event
  link for ticket conditions. Coverage excludes other events, cancellations
  outside the index and detailed service conditions. See [source notes](references/source-notes.md).

## Use and attribution

The [AT terms](https://at.govt.nz/about-us/about-this-site/terms-conditions/website-mobile-app-digital-terms-of-use)
limit access to personal and domestic service enquiries and authorised business
with AT. Under the [copyright statement](https://at.govt.nz/about-us/about-this-site/terms-conditions/copyright-statement)
a single copy is permitted for personal, non-commercial use. Acknowledge
© Auckland Transport, reproduce accurately and avoid misleading or derogatory use.
Marks require permission. MIT covers the code.

A verified empty listing exits 0. No events listed. Transport arrangements unknown.
