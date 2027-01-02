---
name: nz-road-closure-fees
description: "Look up New Zealand temporary road closure charges for events in Waitaki, Mackenzie and Ōtorohanga, and public notification costs in Manawatū. Includes advertised bonds, late and additional road charges. No road status, permit applications or quotes."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,otago,waikato,manawatu-whanganui"
  thecolab.category: "transport"
  thecolab.source_owner: "Waitaki, Mackenzie, Manawatū and Ōtorohanga district councils"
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
  thecolab.source_url: "https://www.waitaki.govt.nz/Services/Fees-and-Charges/Roads-and-Footpaths"
  thecolab.allowed_domains: "www.waitaki.govt.nz,www.mackenzie.govt.nz,www.mdc.govt.nz,www.otodc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Temporary road closure fees

Run one command from this directory. All support `--json`.
Use a short name, district or full council name with or without macrons.
Quote names with spaces, such as `"Manawatū District Council"`.

```bash
python3 scripts/cli.py waitaki
python3 scripts/cli.py mackenzie --json
python3 scripts/cli.py manawatu --json
python3 scripts/cli.py otorohanga --json
```

- Waitaki distinguishes private or commercial events from public events.
  Keep extra roads and late charges separate. The table gives no late cut-off.
- Mackenzie lists disbursements, the event or group fee, late applications,
  advertising and damage inspection. Preserve the notice period and excluded
  costs. Cloud servers can receive HTTP 403. If blocked, run from a home connection.
- Manawatū lists public notification at cost. The full closure price is unknown.
- Ōtorohanga separates approved community events from other events on sealed
  and unsealed roads. Include the section conditions, possible bond waiver
  and repair terms. Leave 30 seconds between requests to this council.

Quote the exact `charge` and `fee_nzd` including any base fee wording.
Include the section, conditions, GST treatment, NZD, July–June fee year
(`latest_data`, Pacific/Auckland), page update date when known, UTC
retrieval time, source URL and council copyright. Give returned and total
counts, naming and counting skipped rows if partial. Missing amounts are
unknown. No totals, eligibility decisions, road status or permit applications.

See [source notes](references/source-notes.md).

## Reuse

- [Waitaki](https://www.waitaki.govt.nz/About-this-site) permits personal,
  informational, non-commercial use with source and copyright acknowledged.
- [Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use),
  [Ōtorohanga](https://www.otodc.govt.nz/about-council/about-this-site/terms-disclaimers-copyright-privacy)
  and [Manawatū](https://www.mdc.govt.nz/site-details/copyright-notice)
  allow personal non-commercial use with source and copyright acknowledged.
  Reproduce accurately. Avoid derogatory or misleading use. Third-party
  rights apply. See [Manawatū terms](https://www.mdc.govt.nz/site-details/terms-and-conditions).

The council robots.txt exclusions for Waitaki, Mackenzie and Manawatū do not cover the fee pages used here. Ōtorohanga asks for 30 seconds between requests. Each lookup makes one request, so wait 30 seconds before repeating it.
