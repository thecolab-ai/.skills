---
name: gisborne-bus-fares
description: "Look up Gisborne, New Zealand bus fares on GizzyBus and Waka Kura school buses. Compare one-way cash and Bee Card prices, daily and weekly caps, youth, SuperGold and Community Connect rates, and free transfer conditions. No fare calculations, eligibility checks or timetables."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "gisborne"
  thecolab.place: "gisborne"
  thecolab.category: "transport"
  thecolab.source_owner: "Gisborne District Council"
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
  thecolab.source_url: "https://www.gdc.govt.nz/services/bus-services/fares-and-travel-information"
  thecolab.allowed_domains: "www.gdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# Gisborne bus fares

Run from the skill folder to read [Gisborne District Council’s fare table](https://www.gdc.govt.nz/services/bus-services/fares-and-travel-information) for both GizzyBus city routes and Waka Kura school buses.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
```

- Quote the applicable passenger label and payment method. One-way fares and caps are NZD. Preserve the published age bands and off-peak hours (Pacific/Auckland).
- `Free` is explicit. A dash becomes JSON null and leaves the amount unknown. Do not apply a Bee Card cap to cash fares.
- Read `meta.child_rule` for young children outside the table. Include relevant transfer exceptions in `meta.fare_conditions`, plus `cap_rule` and `community_connect_rule` when applicable.
- Give `meta.latest_data` as the page modification time. Fare effective dates are unknown. Retrieval is UTC.
- Some cloud networks receive HTTP 403 (exit 4). Run from a New Zealand home connection where possible.

## Reuse and tests

Attribute © Gisborne District Council. The [terms](https://www.gdc.govt.nz/terms-and-conditions) allow non-commercial personal or internal business use and accurate informational reproduction with acknowledgement of source and copyright. Avoid misleading or derogatory use. Sale and commercial exploitation are prohibited. Marks and logos require permission.

See [source notes](references/source-notes.md) for parsing details. `scripts/provenance.py` supplies JSON metadata. Run `scripts/test_contract.py` for offline checks and `scripts/smoke_test.py` for one live probe.
