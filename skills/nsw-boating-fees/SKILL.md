---
name: nsw-boating-fees
description: "Read New South Wales boat and personal watercraft (PWC) licence, test and vessel registration fees, including length bands, concessions, transfers, certificates, personalised numbers and Boatcode. No fee calculator or eligibility assessment."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "transport"
  thecolab.source_owner: "NSW Government"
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
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.nsw.gov.au/driving-boating-and-transport/maritime-licences/boat-and-pwc-licences/licence-and-test-fees"
  thecolab.allowed_domains: "www.nsw.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW boat and PWC fees

Read Transport for NSW's [boat and personal watercraft licences and tests](https://www.nsw.gov.au/driving-boating-and-transport/maritime-licences/boat-and-pwc-licences/licence-and-test-fees) or [vessel registration fees and concessions](https://www.nsw.gov.au/driving-boating-and-transport/boating-and-marine/boat-and-vessel-registration/fees-and-concessions).

```bash
python3 skills/nsw-boating-fees/scripts/cli.py licence --json
python3 skills/nsw-boating-fees/scripts/cli.py licence --table tests
python3 skills/nsw-boating-fees/scripts/cli.py registration --table type --json
python3 skills/nsw-boating-fees/scripts/cli.py registration --json
```

- Omit `--table` for the whole fee schedule. For `licence`, choose `licences` or `tests`. Keep the age, concession, duration and upgrade or combined test wording.
- For `registration`, choose `length` (metres and maximum fee), `type` (PWC and unpowered barge), `transfer`, `personalised`, `certificate` or `boatcode`. Read both length and type tables when looking up vessel registration. Do not assign a length to the maximum or infer which table applies.
- Quote the item and named amounts in AUD. Include relevant GST, transfer, travel and concession wording from `meta`. **Several listed concession fees differ from the general percentage wording.** Keep both printed amounts, flag the discrepancy and refer to Transport for NSW. No calculation, eligibility assessment or transaction. See the page for the original nested eligibility criteria.
- Give the source, schedule date (`effective_from`), page revision (`latest_data`) and UTC retrieval time. Dates are NSW calendar dates. The registration effective date appears above the vessel tables. Separate dates for associated services are unknown.
- JSON `total` counts all fee rows on one page, `returned` counts matches and `paging_complete` covers the requested schedule. Exit 2 indicates bad input, 3 missing time zone, 4 blocked, 5 network failure and 6 changed or expired tables. See [source notes](references/source-notes.md).

© State of New South Wales. For current information go to www.nsw.gov.au. [Copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright) generally permits reuse under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain notices and check exceptions including third-party content and government marks. Tables and notes are selected and reformatted.
