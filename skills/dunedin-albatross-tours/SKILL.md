---
name: dunedin-albatross-tours
description: "Look up Dunedin Royal Albatross Centre tour durations, advertised starting prices and NZD adult, child, family, private group and combo fares in New Zealand. No bookings, wildlife sightings or session availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago"
  thecolab.place: "dunedin"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Royal Albatross Centre"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://albatross.org.nz/tours/"
  thecolab.allowed_domains: "albatross.org.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Royal Albatross Centre tour prices

Use the [tour list](https://albatross.org.nz/tours/) to find a Dunedin tour
and its duration, tour types and published summary. Pass its slug or full
display name for visitor prices. Matching ignores case, accents, quotes and
dash variations. Use the summary to distinguish inclusions and self-drive
combos. It does not establish wildlife sightings.

```sh
python3 scripts/cli.py
python3 scripts/cli.py albatross-classic
python3 scripts/cli.py private-royal-tour --json
python3 scripts/cli.py "Private Unique Tour" --json
```

Quote NZD alongside the visitor type, group size or age conditions and the
source link. Include any group suitability statement from `group_notes`.
An empty list means no such statement was identified. Group suitability
does not establish a per-person price. The private tour's starting price may be for an extra person.
In JSON, `meta.from_price_matches` lists visitor types with the same amount
as the card. A match alone does not establish who qualifies. A blank infant
price is unknown even when the centre requires a ticket.

The pages give no price date or validity window. `meta.price_date` is null
and `retrieved_at` is UTC. Extra fees, tax treatment, availability, sightings
and final booking totals are unverified. No session times or bookings.

`--json` returns `meta` and `results`. Each list is a single page. Check
`paging_complete`, `total`, `returned` and `partial`. Identify skipped rows
from `skipped` and never treat partial results as a complete price list.
On detail lookups, `listing_skipped` and `listing_skipped_count` flag any
other damaged cards separately from fare omissions. An empty tour grid
or empty fare tables also set `partial` to true. Report
availability or prices as unknown even when the skipped count is zero.
Exit 2 means invalid input or no match, 4 blocked or rate limited, 5 network
failure and 6 unverifiable source. Report the price as unknown on failure.

## Access and terms

Read-only public HTML on albatross.org.nz. No login or booking widget.
The centre links a [privacy policy](https://albatross.org.nz/privacy-policy/).
No open licence or commercial reuse grant was identified on the tour pages.
Confirm permission before republishing data. See [source notes](references/source-notes.md).
