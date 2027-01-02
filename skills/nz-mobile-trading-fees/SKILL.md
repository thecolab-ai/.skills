---
name: nz-mobile-trading-fees
description: "Read New Zealand mobile shop, food truck, hawker and stall permit fees in Timaru, Ōtorohanga and Mackenzie. Includes listed durations, multiple-outlet terms and inspection charges. No food registration fees, quotes or approvals."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "canterbury,waikato"
  thecolab.category: "government"
  thecolab.source_owner: "Timaru, Ōtorohanga and Mackenzie district councils"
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
  thecolab.source_url: "https://www.timaru.govt.nz/council/publications/fees-and-charges/licence-fees/bylaw-licences"
  thecolab.allowed_domains: "www.timaru.govt.nz,www.otodc.govt.nz,www.mackenzie.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Mobile trading fees

Read a council's listed mobile shop, stall or public trading charges.
Run from this directory. All three councils support `--json`.
District names also work with macrons and a District or District Council suffix.
Timaru and Mackenzie sometimes refuse cloud connections. Try a home
connection if blocked.

```bash
python3 scripts/cli.py timaru
python3 scripts/cli.py otorohanga --json
python3 scripts/cli.py mackenzie --json
```

- Timaru covers annual, multiple-outlet, monthly and one-day permits.
  Retain the first-unit and additional-unit wording. Street dining and
  enforcement charges are outside scope.
- Ōtorohanga also works with a macron. Keep annual per-site, temporary
  per-location and one-day terms separate. Allow at least 30 seconds
  between requests to this council.
- Mackenzie lists a licence and conditional compliance inspections.
  No licence duration is given here. Two related charges come from the
  separate Environmental Health table. Keep the sections distinct and
  preserve all inspection intervals and percentage terms.

Quote the full `section`, `charge` and `fee_nzd` together with
`conditions`, including GST and any cost recovery notes. Cite the council,
copyright, URL, NZD, July–June fee year (`latest_data`, Pacific/Auckland),
`page_updated` if known and UTC retrieval time. Report `returned` out of
`total` rows and name any `skipped` when `partial`. Missing charges are
unknown. One unpaged source per request.

No food business registration, site availability, application forms,
eligibility decisions or totals. Other charges may apply.
See [source notes](references/source-notes.md).

## Reuse

- [Timaru copyright](https://www.timaru.govt.nz/site-info/copyright)
  allows personal, informational and non-commercial use. Other use
  requires written permission. See [terms](https://www.timaru.govt.nz/site-info/terms-and-conditions).
- [Ōtorohanga](https://www.otodc.govt.nz/about-council/about-this-site/terms-disclaimers-copyright-privacy)
  and [Mackenzie](https://www.mackenzie.govt.nz/pages/terms-of-use)
  allow personal non-commercial use with source and copyright acknowledged.
  Reproduce accurately, avoid derogatory or misleading use and respect
  third-party rights.
