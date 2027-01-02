---
name: coromandel-boat-ramp-fees
description: "Check which Thames-Coromandel, New Zealand council boat ramps require payment and look up day pass and annual permit prices for launch only or launch and trailer parking. Excludes private ramps, payments and space availability."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "waikato"
  thecolab.place: "thames-coromandel"
  thecolab.category: "transport"
  thecolab.source_owner: "Thames-Coromandel District Council"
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
  thecolab.source_url: "https://www.tcdc.govt.nz/Facilities-and-Recreation/Boat-Ramps-Harbours-and-Wharves/Recreational-Boat-Ramps/Recreational-Boat-Ramp-and-Boat-Trailer-parking-fees"
  thecolab.allowed_domains: "www.tcdc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coromandel boat ramp fees

Read the [council payment list](https://www.tcdc.govt.nz/Facilities-and-Recreation/Boat-Ramps-Harbours-and-Wharves/Recreational-Boat-Ramps/Recreational-Boat-Ramp-and-Boat-Trailer-parking-fees)
and its [service overview](https://www.tcdc.govt.nz/Facilities-and-Recreation/Boat-Ramps-Harbours-and-Wharves/Recreational-Boat-Ramps).
Run from this folder with Python 3.10+.

```bash
python3 scripts/cli.py --place "Mercury Bay"
python3 scripts/cli.py --place Kopu --json
python3 scripts/cli.py --json
```

Omit the place to see every named paid ramp. The place matches part of
an area or ramp name ignoring case, macrons, quotes and dash styles.
Try `Kopu ramp`, `Beach Rd` or either name of a slash-separated ramp.
`results` contains the
matching ramps. `meta.total` counts all listed ramps and `meta.returned`
counts matches. A missing ramp does not establish free access. Unmatched
queries on a complete list exit 2. If `meta.partial` is true, report
`skipped_count` and `skipped`. Omitted prices are unknown.

Report the shared NZD prices from `meta.fees` with their pass and parking
labels. When present, `meta.pass_coverage` gives the scope of both passes
and `meta.permit_plate` identifies the vehicle used for registration.
Keep annual validity from purchase. Parking is limited to designated
areas and spaces are not guaranteed. `service_fee_change` is the NZ date of
the general fee increase on the overview. Individual rate dates, GST status
and page freshness are unknown. Retrieval is UTC.

[Council terms](https://www.tcdc.govt.nz/Site-Footer/Sub-Footer-Links/Disclaimer/Terms-and-Conditions)
limit access, viewing and printing to lawful personal non-commercial use.
Copyright belongs to Thames-Coromandel District Council or its related parties.
No commercial exploitation. Modification, copying, reproduction or republication
requires written authorisation.

See [source notes](references/source-notes.md). `scripts/provenance.py`
builds envelopes. Use `scripts/test_contract.py` offline and
`scripts/smoke_test.py` for fixture and live checks.

The exclusions in Thames-Coromandel District Council robots.txt do not cover the pages used here.
