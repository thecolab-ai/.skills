---
name: coromandel-roadworks
description: "Search Thames-Coromandel District Council roadwork and event traffic notices in New Zealand by road, town or event. Includes published closure hours, limited access wording and a weekly works PDF link. Excludes real-time road status, highway feeds and PDF contents."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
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
  thecolab.source_url: "https://www.tcdc.govt.nz/Our-Services/Transport-Roads-and-Road-Safety/Road-and-Highway-Conditions"
  thecolab.allowed_domains: "www.tcdc.govt.nz"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Coromandel roadworks and event notices

Search the [council roadworks panels](https://www.tcdc.govt.nz/Our-Services/Transport-Roads-and-Road-Safety/Road-and-Highway-Conditions)
from this folder. Use a substring of the heading or body, ignoring
case, macrons, quotes and dash styles. Road abbreviations such as Rd
and Dr work. SH25, SH 25 and State Highway 25 match the same route.
Omit the filter for all specific notices.

```bash
python3 scripts/cli.py --search Rangihau
python3 scripts/cli.py --search Coroglen --json
```

- Keep each heading with its full notice, including weather provisos,
  daily reopening periods and exceptions. Preserve the published dates
  and times (Pacific/Auckland). Some omit the year. No update stamp is
  shown. Report UTC retrieval and source. Notices may have expired.
- These panels exclude the homepage alerts and general highway sections.
  No match tells you nothing about access. Never infer a road is open,
  closed or safe now. Report matches, total and any skipped headings.
- Show the weekly PDF link and both labels in `meta.schedule` separately.
  The caption and document title can disagree. Neither dates the
  individual notices. The optional `meta.travel_times_url` links to a
  separate council travel times document. PDF contents are unverified.

[Council copyright and terms](https://www.tcdc.govt.nz/Site-Footer/Sub-Footer-Links/Disclaimer/Terms-and-Conditions)
permit lawful personal non-commercial access, viewing and printing only.
No commercial exploitation. Modification, copying, reproduction or
republication requires written authorisation. Credit Thames-Coromandel
District Council and related rights holders.

See [source notes](references/source-notes.md). JSON uses
`scripts/provenance.py`. Use `scripts/test_contract.py` offline and
`scripts/smoke_test.py` live.

The exclusions in Thames-Coromandel District Council robots.txt do not cover the pages used here.
