---
name: bay-of-plenty-bus-fares
description: "Look up Baybus Bee Card and cash fares in the Bay of Plenty, New Zealand. Read Tauranga, Western Bay, Rotorua and Eastern Bay service tables by passenger category, with Daysaver and concession conditions. No 2027 Motu Move rates, trip pricing or eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "bay-of-plenty"
  thecolab.category: "transport"
  thecolab.source_owner: "Bay of Plenty Regional Council Toi Moana"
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
  thecolab.source_url: "https://www.baybus.co.nz/fares-and-bee-card/fares/tauranga-and-western-bay-fares"
  thecolab.allowed_domains: "www.baybus.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Bay of Plenty bus fares

Look up a published fare panel for a Baybus service and passenger group. Use `tauranga` for Tauranga and Western Bay, `rotorua` for Rotorua and nearby services or `eastern` for Eastern Bay. The Whakatāne to Tauranga matrix is on the Eastern Bay page.

```sh
python3 scripts/cli.py tauranga --service urban --passenger youth
python3 scripts/cli.py rotorua --service urban --passenger adult --json
python3 scripts/cli.py eastern --service "Whakatane - Tauranga" --passenger adult --json
```

- Both filters are optional. `--service` matches a substring of the service heading ignoring case and macrons. `--passenger` takes `adult`, `youth`, `community`, `tertiary-senior` or `supergold`. Omit both for all single-price panels on one page.
- Keep the full panel together. `service_context` includes route details. Each table carries the preceding text, which can include a footnote about the previous table. Read all contexts and the trailing note before quoting a fare. Some SuperGold panels contain only text. Quote conditions without deciding eligibility.
- Read rows in published order, including all matrix headings. Prices are NZD and times are Pacific/Auckland. A merged youth Daysaver price appears under both time periods. A dash or missing fare is unknown. Preserve N/A and Free as printed. Do not infer the reverse fare or price a journey.
- Repeat the payment notice and the coverage limit. Dates are unknown. Baybus announces a 2027 change with dates pending. Only the single-price sections are included. Some pages also show undated “Current” and “From 20 July” comparison tables. These are excluded and the result is partial. Never promise that a fare applies on a given date.

## Terms and checks

Attribute © Bay of Plenty Regional Council Toi Moana. Its [terms](https://www.boprc.govt.nz/terms-of-use) permit personal, informational and non-commercial use only. Reproduce accurately, acknowledge source and copyright, avoid misleading or derogatory use and make no warranties. Republishing on another site requires written permission. Third-party rights are excluded. The code licence does not cover the fare data.

See [source notes](references/source-notes.md) for coverage and errors. `scripts/provenance.py` provides JSON metadata. Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for live checks.
