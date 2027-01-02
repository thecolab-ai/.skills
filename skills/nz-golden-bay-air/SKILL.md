---
name: nz-golden-bay-air
description: "Look up Golden Bay Air seasonal flight timetables, fares and baggage notes in New Zealand for Karamea, Takaka, Nelson and Wellington. Includes minimum fares and holiday exceptions. Published schedule only, no date-specific confirmation, availability or bookings."
license: MIT
compatibility: "Requires Python 3.10+ with network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "west-coast,tasman,nelson,wellington"
  thecolab.category: "transport"
  thecolab.source_owner: "Golden Bay Air Limited"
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
  thecolab.source_url: "https://goldenbayair.co.nz/flights/scheduled-flights"
  thecolab.allowed_domains: "goldenbayair.co.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "degraded"
  thecolab.maintainer: "@adam91holt"
---

# Nz Golden Bay Air

Use `scripts/cli.py` only for bounded public read-only pages. Do not add account,
cart, checkout, booking, or payment flows. Read `references/source-notes.md` and
verify parsers with fixtures before running `scripts/smoke_test.py`.

Return data with the provenance envelope from `scripts/provenance.py`: source
URL, publisher, retrieval time, known data licence and source-stated latest data.
See `references/source-notes.md` for errors and optional spatial output.
Run in this directory. Omit the route for all four tables or choose
`karamea-takaka`, `karamea-nelson`, `nelson-takaka` or `wellington-takaka`.

```sh
python3 scripts/cli.py karamea-takaka
python3 scripts/cli.py --json
```

A quoted pair such as `"Tākaka to Wellington"` or `"Wellington–Tākaka"`
selects the same two-way table. Read the direction on each schedule.
Only Karamea to Nelson is accepted for the one-way route.

Return the [scheduled flights](https://goldenbayair.co.nz/flights/scheduled-flights)
season dates, direction, published period labels, departure, arrival,
days and footnotes together. Times are local (Pacific/Auckland).
Retrieval is UTC. Karamea to Nelson is listed one way and may stop in
Takaka. A contact row gives no scheduled times. Never invent a return leg.

**Date limitations.** In the 2026–27 Wellington tables, “18 Dec-3 Jan 26”
has an ambiguous year and the March labels skip 15 March. Preserve any
ambiguity and the January footnote. Never assign a date or confirm a
flight from these patterns. Holiday service can differ.

Report any `meta.partial` result with `skipped_count` and the affected
directions in `skipped`. A header without prices means the fare is unknown.
Use `meta.passenger_labels` for the published age bands when present.
Read each fare table with its header and direction. An empty top-left
cell marks the direction column. Prices marked pp are per person, dollars
assumed NZD. Preserve seasonal columns, minimum fare requirements, holiday
supplements and baggage notes in kg. No quotes, individual availability,
itinerary planning or bookings.

Golden Bay Air Limited retains copyright. No open licence or commercial
reuse permission identified. See [operator terms](https://goldenbayair.co.nz/info/terms-and-conditions)
and [source notes](references/source-notes.md).
