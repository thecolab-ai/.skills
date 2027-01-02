---
name: nsw-live-traffic
description: "Look up road incidents and roadworks in New South Wales, Australia, from Live Traffic NSW. Search by road name, suburb or map bounds for crashes, closures, traffic impacts and published work times. No travel times, forecasts or route planning."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "Transport for NSW"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.livetraffic.com/"
  thecolab.allowed_domains: "www.livetraffic.com,opendata.transport.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Live Traffic NSW

Use Python 3.10+ and the public feeds. Run from this skill directory.

```bash
python3 scripts/cli.py incidents --limit 3 --json
python3 scripts/cli.py roadworks --road "Pacific Highway" --limit 2
python3 scripts/cli.py roadworks --bbox 150.5,-34.2,151.5,-33.5 --format geojson --limit 2
```

- Query each layer separately. These are listings, including future works.
  Only records marked ended are excluded. Report the publication time,
  `impactingNetwork` flag and any schedule. A missing listing cannot
  establish that a road is open. Other layers and unreported events are outside scope.
- Optional `--road` and `--suburb` are case-insensitive substrings of the
  same road's main street and suburb. Cross streets are shown only.
  `--bbox minLon,minLat,maxLon,maxLat` tests inclusive WGS84 point
  containment locally. An event marker can be outside a box even if part
  of the affected road crosses it.
- Both commands check one full snapshot and return the most recently
  updated matches. `--limit` defaults to 10 (1–100). Report `total_matches`
  and flag `truncated` results. A search with no listings gives an explicit
  error. Never turn a failed request into an all-clear.
- `--json` returns `meta` and `results`. `--format geojson` returns a
  FeatureCollection with the same metadata. Timestamps ending in Z are UTC.
  Periods retain the source's local clock text. NSW generally observes
  AEST/AEDT (Australia/Sydney), with regional exceptions. No time zone
  offset is supplied on period strings. `roadextent` and lane details
  describe the impact. A `closureType` code alone does not establish closure.

Credit Transport for NSW, [Live Traffic Hazards](https://opendata.transport.nsw.gov.au/dataset/live-traffic-hazards),
under [CC BY 4.0](https://opendata.transport.nsw.gov.au/datalicence).
Results and samples are filtered extracts with timestamps converted to UTC.
The [acceptable use policy](https://opendata.transport.nsw.gov.au/sites/default/files/2024-09/TfNSW-Acceptable-Use-Policy.pdf)
prohibits excessive or disruptive use. See `references/source-notes.md` for
coverage and freshness checks. Run `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixtures and one live lookup.
