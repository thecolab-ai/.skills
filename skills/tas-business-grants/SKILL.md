---
name: tas-business-grants
description: "Search the Australian state of Tasmania’s business grants, loans and subsidies finder. Read funding amounts and closing dates where listed. No eligibility or open-status decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "business"
  thecolab.source_owner: "Business Tasmania"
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
  thecolab.source_url: "https://www.business.tas.gov.au/grants-tasmania/business-grants"
  thecolab.allowed_domains: "www.business.tas.gov.au,dxp-au-search.funnelback.squiz.cloud"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Business Tasmania grant and funding finder

Use the [funding finder](https://www.business.tas.gov.au/grants-tasmania/business-grants) to search for programs for Tasmanian businesses. Give the exact `program` identifier from a listing to read the department's program text, including amounts and dates where supplied. No applications or external provider pages are accessed.

```bash
python3 skills/tas-business-grants/scripts/cli.py --page 2 --json
python3 skills/tas-business-grants/scripts/cli.py --search solar
python3 skills/tas-business-grants/scripts/cli.py --program drought-loan --json
```

Omit filters for the first page. The search covers a single page of up to ten entries. Use `meta.next_page` until null. The listed count covers the search, while `returned` counts this response and `paging_complete` is true only for single-page lookups.

Preserve program wording and conditions. Dollars are AUD unless specified. The finder gives no update date. On a program page `latest_data` is the page modification time with its source offset. Retrieval is UTC. Tasmania uses Australia/Hobart with daylight saving. National deadlines may use another zone. Leave unspecified times and missing deadlines unknown. Listing, “ongoing” wording or a future date do not confirm applications are open.

For the embedded search service, [robots.txt](https://dxp-au-search.funnelback.squiz.cloud/robots.txt) disallows automated access to this path. Check that your use is allowed. The program page command accesses only Business Tasmania.

© Tasmanian Government. The [copyright notice](https://www.tas.gov.au/codi) permits non-commercial download, printing and reproduction acknowledging the owner and source location. Other uses require permission unless separately authorised. See [source notes](references/source-notes.md).

Business Tasmania’s robots.txt excludes /search/ and administrative paths outside the program lookup.
