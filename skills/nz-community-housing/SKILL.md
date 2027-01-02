---
name: nz-community-housing
description: "Look up a New Zealand community housing provider by organisation name in the CHRA public register. Find registration status, performance standard labels, provider number, NZBN, registration date and operating locations. Excludes housing vacancies, tenant details and waiting list statistics."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "Community Housing Regulatory Authority"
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
  thecolab.source_url: "https://www.chra.hud.govt.nz/about-chra/the-register"
  thecolab.allowed_domains: "www.chra.hud.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ community housing providers

Search organisations displayed on the [Community Housing Regulatory Authority register](https://www.chra.hud.govt.nz/about-chra/the-register).

```bash
python3 skills/nz-community-housing/scripts/cli.py Ngati --json
python3 skills/nz-community-housing/scripts/cli.py "Accessible Properties" --detail --json
python3 skills/nz-community-housing/scripts/cli.py "Queenstown Lakes" --detail --json
```

- Search for a phrase in the organisation name, ignoring case and macrons. Keep the published spelling. Omit `--json` for text. Add `--detail` when one displayed match is expected.
- Give CHRA's registration status and five separate performance labels as published. Link to the provider page for notices and history. No assessment of compliance, eligibility, housing availability or tenant circumstances.
- Details include registration class, provider number, entity type, legal entity registration number, NZBN, registration date and operating locations when published. A null NZBN means CHRA omitted it. Never substitute the legal entity number. Dates use NZ calendar days. Neither page shows a reliable update date. Retrieval times are UTC.
- Report matches among verified displayed rows only. Include any partial warning and the skipped rows. An unreadable row can limit search and uniqueness checks. The site displayed 100 rows at verification without an independent count or next link. `total` and `paging_complete` remain null because there may be a cap. No match leaves registration unknown.
- Credit CHRA and acknowledge Crown copyright. The [copyright statement](https://www.chra.hud.govt.nz/copyright-statement) allows reuse under CC BY 4.0 unless otherwise indicated. Reproduce accurately and avoid misleading use. Exceptions include third-party content, logos, design and imagery.

See [source notes](references/source-notes.md) for parsing and limits.

If no readable organisation matches and rows were skipped, the lookup exits 6.
