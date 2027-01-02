---
name: nz-council-consultations
description: "Read first-page Have Your Say consultation listings for Whangārei, Palmerston North and Horowhenua in New Zealand. Returns proposal links, summaries and published closing text on current or closed indexes. Partial archive coverage. No live status or submissions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "northland,manawatu-whanganui"
  thecolab.category: "government"
  thecolab.source_owner: "Whangārei, Palmerston North and Horowhenua councils"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.wdc.govt.nz/Whats-new/Have-your-say/Current-Consultations"
  thecolab.allowed_domains: "www.horowhenua.govt.nz,www.pncc.govt.nz,www.wdc.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ council Have Your Say listings

Read page one of a council's current index or use `--closed` for its closed
index. Run from this skill directory.

```bash
python3 scripts/cli.py whangarei
python3 scripts/cli.py whangarei --closed --json
python3 scripts/cli.py palmerston-north --json
python3 scripts/cli.py palmerston-north --closed --json
python3 scripts/cli.py horowhenua --json
python3 scripts/cli.py horowhenua --closed --json
```

**Always report coverage.** `meta.returned` counts proposals on this page.
`total` and `pages` are null where unspecified. Palmerston North and Whangārei
use form controls for later pages. When `paging_complete` is false, more pages
exist. Horowhenua shows one list without a total, so `partial` stays true.
An explicit no-results notice is returned as a `notice` row. Missing or
inconsistent lists are errors.

Use the published title, link, `closing_text` and `summary` together. The
summary may include later stages or be the only source of a date. Null
closing text means there is no separate label. Dates and times are local
(Pacific/Auckland). Leave omitted years and times unknown. Cite the council
index and UTC retrieval time. Index revision dates are unknown.

Current and closed are council page labels. A current page may list past
deadlines. Never infer that submissions are open, a decision has been made
or a proposal is absent from later pages. No form access or submissions.
See [source notes](references/source-notes.md).

## Reuse

- [Whangārei copyright](https://www.wdc.govt.nz/Council/About-the-website/Disclaimer-and-copyright) permits personal, informational, non-commercial use. Other copying or republication requires permission.
- [Horowhenua copyright](https://www.horowhenua.govt.nz/General-Pages/Disclaimer-and-Copyright) allows printing individual pages and downloading a single copy for personal, non-commercial use. Reproduce accurately, avoid misleading or derogatory use and acknowledge the source and council copyright.
- [Palmerston North](https://www.pncc.govt.nz/SiteInfo/TermsConditions) describes
  most council material as Creative Commons with written attribution. The page links
  the general Creative Commons site. Check the specific licence and exceptions,
  including third-party content and emblems, before reuse.
