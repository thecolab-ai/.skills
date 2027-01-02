---
name: milford-sound-mitre-peak
description: "Look up Milford Sound cruise times and NZD prices by age in New Zealand for Mitre Peak Cruises, including walk, coach and flight packages from Te Anau and Queenstown. No live availability, booking or fare decision."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "southland"
  thecolab.place: "milford-sound"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Mitre Peak Cruises"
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
  thecolab.source_url: "https://www.mitrepeak.com/milford-sound-packages/"
  thecolab.allowed_domains: "www.mitrepeak.com"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mitre Peak Cruises

Use the [Milford Sound package pages](https://www.mitrepeak.com/milford-sound-packages/) and [general reservation terms](https://www.mitrepeak.com/terms-and-conditions/) together. Read one package per call.

```sh
python3 scripts/cli.py cruise
python3 scripts/cli.py fly --json
```

| Argument | Package |
| --- | --- |
| cruise | Cruise only from Milford Sound, with separate October–April and May–September times |
| track | Cruise and Milford Track walk from Milford Sound |
| walk | Coach, cruise and walk from Te Anau |
| coach | Coach and cruise from Queenstown |
| fly | Scenic flight and cruise from Queenstown |
| coach-fly | Coach, cruise and flight from Queenstown |
| heli | Helicopter and cruise from Queenstown |

Return the package name and `meta.quick_details` with the age-labelled prices and `meta.general_terms`. Prices are NZD including GST. The index advertises starting prices. The general terms and specific listings can disagree, particularly on infant fares, paid accompaniment and the minimum age. Preserve both. Never resolve a conflict into a fare or eligibility decision.

Use `meta.trip_details` for listed cruise and walk lengths, pick-up wording and selected inclusions. Distinguish the Milford Track guided walk from the shorter walks on the Te Anau trip. An omitted inclusion is unknown. Report any `meta.skipped` and `meta.skipped_rows` with the verified prices.

Use Pacific/Auckland time. Preserve the month ranges. A package departure can be a coach or flight departure. The coach-fly page labels a full-day value “Departs”. TBD means unknown. The pages lack effective dates. JSON includes UTC retrieval, both source links, price count and partial coverage. No live sailing status, availability, cancellation checks, booking or payments.

The operator's [terms](https://www.mitrepeak.com/terms-and-conditions/) allow prices to change without notice. No open licence or commercial reuse grant identified. Attribute Mitre Peak Cruises and check permission before reuse. See [source notes](references/source-notes.md). JSON uses `scripts/provenance.py`. Check with `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
