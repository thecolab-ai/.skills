---
name: au-atsb-investigations
description: "Browse Australian Transport Safety Bureau aviation, marine and rail investigations by register page. Filter the selected page by title or investigation number for listed dates and official links. Excludes whole-register search, findings and live incident alerts."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Australian Transport Safety Bureau"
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
  thecolab.source_url: "https://www.atsb.gov.au/investigations"
  thecolab.allowed_domains: "www.atsb.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ATSB investigation register

Read one page from the [Australian Transport Safety Bureau](https://www.atsb.gov.au/investigations)
investigations register. The default is page 1, sorted by occurrence
date by the site. Use `--keyword` for a case-insensitive
substring of the title or investigation identifier on that page only.
Both ignore accents and quotes and treat dashes as spaces.

```bash
python3 skills/au-atsb-investigations/scripts/cli.py --keyword "Spirit of Tasmania"
python3 skills/au-atsb-investigations/scripts/cli.py --page 2 --json
```

- Cite the ATSB, investigation number, title, source link and listed
  calendar date. Preserve differing dates in a title. Do not infer the
  incident time, cause, publication date, findings or investigation status.
- `meta.latest_data` is the latest card date among matches. The refresh time
  is unknown. Include UTC retrieval time, page and page count. Cached pages
  can differ. The register may move between requests.
- `total` counts matches among `page_rows`. The register-wide total is unknown.
  Use `next_page` with `--page` to continue. Null means no later page.
  `paging_complete` is false when the call covers only part of the register.
- Report any `meta.skipped_count` and `meta.skipped` cards.
  They count towards `page_rows`. If no verified match remains on
  a damaged page the command exits 6.
- Exit 2 means invalid input or no match on this page, 4 blocked or rate
  limited, 5 network failure and 6 changed or unverifiable data.

© Commonwealth of Australia. Attribute the Australian Transport Safety
Bureau. [ATSB copyright](https://www.atsb.gov.au/copyright) provides
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless otherwise
noted, excluding the Commonwealth Coat of Arms, ATSB logo and third-party
material. Dates and whitespace are normalised.
See [source notes](references/source-notes.md).

ATSB robots.txt excludes /search/ and administrative pages and leaves the investigations listing accessible.
