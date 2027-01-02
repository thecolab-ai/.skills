---
name: nt-park-passes
description: "Northern Territory, Australia NT Parks Visitor Pass prices and listed national parks and reserves by region. Look up adult, child, family and concession fees for each duration and published exclusions. No eligibility decisions, live access checks, camping prices or purchases."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nt"
  thecolab.category: "travel-and-tourism"
  thecolab.source_owner: "Northern Territory Government"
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
  thecolab.source_url: "https://nt.gov.au/parks/visitor-pass"
  thecolab.allowed_domains: "nt.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NT Parks Visitor Pass

Run from the skill directory to read the [NT Government pass page](https://nt.gov.au/parks/visitor-pass).

```bash
python3 scripts/cli.py fees
python3 scripts/cli.py parks --find Watarrka --json
```

- **fees** lists the published durations. Return each AUD amount with
  the full category label, including child ages and family composition.
- **parks** lists the park and region columns. Filter either by a
  substring with `--find`, ignoring case, accents, quotes and dash styles.
  A search for Kakadu or Uluru-Kata Tjuta can return a separate-pass
  result (`excluded: true`, `region: null`). Keep these out of the NT list.
  A missing match leaves the pass requirement unknown.
- Report `meta.skipped_count` and `meta.skipped` when present. A skipped
  fee or park has no verified value.
- Include the relevant `meta.conditions`, page URL, NT revision date
  (ACST, UTC+09:30) and UTC retrieval time. Keep resident rules,
  concession requirements, separate camping and walking fees and federal
  exclusions intact. Kakadu and Uluru-Kata Tjuta have separate passes.
  No current access, individual eligibility, payment or booking checks.

Use for permitted private research. [NT copyright](https://nt.gov.au/page/copyright-disclaimer-and-privacy)
restricts reuse to fair dealing for private study, research, criticism or
review, specific licences or permission. No commercial reuse grant identified.
See [source notes](references/source-notes.md).

The NT Government’s robots.txt permits the public pages used here and excludes paths such as `/_media` and `/search`.
