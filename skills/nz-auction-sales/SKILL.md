---
name: nz-auction-sales
description: "Find New Zealand homes AgentProp reports sold at auction, by suburb or city. Retrieve advertised auction results, NZD sale prices, property details and agencies. Look up a single auction link for the full sale date. Covers tracked agencies only, excluding passed-in and private sales. No valuations or advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "AgentProp"
  thecolab.source_type: "commercial"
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
  thecolab.source_url: "https://agentprop.co.nz/sold"
  thecolab.allowed_domains: "agentprop.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ auction sales

Read [AgentProp's sold lots](https://agentprop.co.nz/sold) for reported New Zealand auction sale prices. Covers selected agencies. For coverage and how the auction logs are collected, see [AgentProp's method](https://agentprop.co.nz/method).

```bash
python3 skills/nz-auction-sales/scripts/cli.py search Epsom --json
python3 skills/nz-auction-sales/scripts/cli.py search "Auckland City" --page 2 --json
python3 skills/nz-auction-sales/scripts/cli.py detail https://agentprop.co.nz/auctions/epsom/3-11-orakau-avenue --json
```

- Omit the location to search all tracked sales. The site's suburb or city search can include nearby places. Use each record's own address and location. Omit `--json` for text.
- Give the source link, UTC retrieval time, agency, auction date label and reported NZD sale price. A null `sold_nzd` means the sale price is undisclosed. Never substitute asking prices, bid logs, CV or AI commentary.
- **Year unknown on search cards** and the site update label. Use `detail` with a returned URL for the full NZ auction date (`latest_data`, Pacific/Auckland). The site gives no guarantee of freshness.
- Detail can also include `bid_summary`, the site's recorded bid count and sometimes the opening bid. Keep these separate from `sold_nzd`.
- Search returns at most 24 properties per page. Report `returned` of `total` and follow `next_page` with the same query. Only after a verified first-page zero, the CLI tries one spelling without accents or quotes, replacing dashes with spaces. Report both spellings from `meta.note` and use the second spelling for further pages.
- `paging_complete` marks the last page. `complete` means all matches fit in this response. When `partial` is true, report `skipped_count` and the unreadable listings in `skipped`. Results may change during paging.
- [AgentProp terms](https://agentprop.co.nz/terms) describe public information with no guarantee of full coverage, accuracy or currency. No open licence is stated. Check reuse rights. These records are neither valuations nor advice.

See [source notes](references/source-notes.md) for parsing and checks.
