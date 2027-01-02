---
name: bay-of-plenty-airport-parking
description: "Look up New Zealand Bay of Plenty airport parking prices at Tauranga (TRG) and Rotorua (ROT). Returns public parking fee bands, free periods and cap rules. No cost estimates, bookings, opening hours or availability."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "bay-of-plenty"
  thecolab.category: "transport"
  thecolab.source_owner: "Tauranga City Council and Rotorua Airport"
  thecolab.source_type: "mixed"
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
  thecolab.source_url: "https://airport.tauranga.govt.nz/parking/parking-rates"
  thecolab.allowed_domains: "airport.tauranga.govt.nz,www.rotorua-airport.co.nz,www.tauranga.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bay of Plenty airport parking

From this directory, choose one public car park rates page.

```bash
python3 scripts/cli.py tauranga
python3 scripts/cli.py rotorua --json
```

Add or omit `--json` on either command. Quote the published duration band
and fee in NZD with the car park, source URL, retrieval time and conditions.
The timestamps for retrieval use UTC. Parking periods are local to the
airport (Pacific/Auckland). The fee date is unknown unless shown in
`meta.fees_as_at`. No booking, availability, hours or payment service.

- [Tauranga (TRG)](https://airport.tauranga.govt.nz/parking/parking-rates)
  has separate short and long term tables. Preserve the free period for
  pickup and drop-off with both tables. Extra-day and lost-ticket charges
  are separate rows.
- [Rotorua (ROT)](https://www.rotorua-airport.co.nz/car-parking/)
  lists public car park bands alongside half-hour rates and caps.
  Always include `meta.conditions`. A band alone cannot establish
  the charge for an exact stay. The free car park period does not
  apply to waiting in front of the terminal.

Do not calculate a price, interpolate missing intervals or infer current
validity. See [source notes](references/source-notes.md) for limitations.

## Reuse

[Tauranga City Council terms](https://www.tauranga.govt.nz/terms-of-use)
limit use to personal, informational and non-commercial purposes. Reproduce
accurately with source and copyright acknowledged. Avoid derogatory or
misleading contexts. Reproduction, framing or reformatting on another
website requires express written permission. © Tauranga City Council.
[Rotorua Airport](https://www.rotorua-airport.co.nz/car-parking/) shows a
copyright notice with no open licence stated. MIT covers the code.
