---
name: nz-council-alerts
description: "Search dated New Zealand council service alerts and public notices for Central Otago, Grey or Masterton. Includes water shutdowns, road closures and facilities. No live outage status, safety assessment or complete history."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "otago,west-coast,wellington"
  thecolab.category: "government"
  thecolab.source_owner: "Central Otago, Grey and Masterton District Councils"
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
  thecolab.source_url: "https://www.codc.govt.nz/your-council/alerts"
  thecolab.allowed_domains: "www.codc.govt.nz,www.greydc.govt.nz,www.mstn.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ council alerts

Search one district's public index for dated notices about a street, town or service.

```bash
python3 scripts/cli.py central-otago --find Road
python3 scripts/cli.py grey --find Water --page 2 --json
python3 scripts/cli.py masterton --find "Tay Place" --json
```

Omit `--find` to browse. It matches part of a title, category or index summary, ignoring case,
punctuation, spaces and macrons. A search starting with “planned” excludes that substring in “unplanned”. `--page` starts at 1. Each call reads one index
and shows up to ten matches in council order. Wait at least seven seconds
between calls to the same site. These sites can refuse cloud servers (405).
Run from a New Zealand home connection if needed.

Quote the title, category, listed date and link with council attribution.
Include relevant details from `summary` when supplied. This is the council’s
index excerpt and can be incomplete. Use `matched_fields` to explain a hit.
If a title and summary disagree, report both with the notice link. Keep
the warning. Listings include scheduled events, older announcements, updates
and restorations. They do not establish whether an outage is active or whether
a place is safe. Details, affected addresses, changes and exceptions may only
appear in the linked notice. No complete history or emergency coverage.

JSON counts readable entries indexed, matched and returned. Report
`meta.skipped_count` and `meta.skipped` for damaged notices. With skipped
entries, a page without a verified match exits 6. Follow `meta.next_page`
until null to reach the end of matches (`paging_complete`). Indexes can change
between calls. `listed_at` uses Pacific/Auckland time with offset. `latest_data`
is the latest date listed among the matches, possibly in the future. The page
update date is unknown. `retrieved_at` is UTC. No match on a populated page or unverifiable data
gives a nonzero exit. Never infer no incidents from an error.

## Sources and reuse

- [Central Otago](https://www.codc.govt.nz/your-council/alerts) © Central Otago District Council.
  [Terms](https://www.codc.govt.nz/website-terms-conditions) limit use to personal,
  informational, non-commercial purposes. Credit source and copyright. Other use requires permission.
- [Grey](https://www.greydc.govt.nz/04your-council/b-alerts) © Grey District Council.
  [Terms](https://www.greydc.govt.nz/terms-of-use) allow personal and non-commercial use
  free of charge. Reproduce accurately, acknowledge source and copyright and avoid
  misleading or derogatory use.
- [Masterton](https://www.mstn.govt.nz/council/news/public-notices-and-alerts)
  © Masterton District Council. The footer links a [privacy policy](https://www.mstn.govt.nz/privacy-policy).
  No open reuse licence identified. Check permission before reproducing content.

See [source notes](references/source-notes.md) for parsing and failure checks.

A bare empty list or other unreadable index exits 6. Current conditions remain unknown.
