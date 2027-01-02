---
name: au-red-rooster-oporto
description: "Find Australian Red Rooster and Oporto restaurants by name and read branch addresses and published weekly opening hours. No live open status, holiday confirmation, menu prices or ordering."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Red Rooster and Oporto"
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
  thecolab.pack: "au-commercial-web"
  thecolab.source_url: "https://www.redrooster.com.au/sitemap/"
  thecolab.allowed_domains: "www.redrooster.com.au,www.oporto.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---


# Red Rooster and Oporto Australia

Search the [Red Rooster](https://www.redrooster.com.au/sitemap/) or [Oporto](https://www.oporto.com.au/sitemap/) restaurant directory from this folder. Use a branch name fragment for `find`. For `hours`, use the exact slug or a unique full name or slug ignoring case, accents, quotes and dash styles.

```sh
python3 scripts/cli.py red-rooster find airport --json
python3 scripts/cli.py red-rooster hours airport-west
python3 scripts/cli.py oporto find aspley
python3 scripts/cli.py oporto hours Aspley --json
```

Counts are unique verified branch links in that chain’s single sitemap. Duplicate links with the same label count once. Report skipped test menus, malformed links and schedule entries. Give the branch name, full address and source link. Keep postcodes as printed. Some NT entries omit the leading zero. The hours command includes the published `telephone` and `drive_through` flag. Null means unknown.

Read the branch page’s structured restaurant hours as a regular weekly schedule. Times are local to the restaurant, including daylight saving where applicable (none in QLD, NT or WA). Preserve midnight as printed. The source does not supply a closing date, effective date or guaranteed holiday hours. Include `unknown_days` even if the whole schedule is missing. Retrieval is UTC. Never infer live opening, pickup, delivery, prices or stock.

A directory without usable branch links or a miss with skipped entries exits 6. An unknown branch in a complete directory or invalid input exits 2, blocked access 4, network failure 5, changed or conflicting data 6.

[Red Rooster terms](https://www.redrooster.com.au/terms/) limit use to personal non-commercial home use and prohibit resale, reproduction, publication, licensing and modification. Preserve notices. [Oporto terms](https://www.oporto.com.au/terms-and-conditions/) cover rewards and other programmes. No open licence or commercial reuse grant found for restaurant data. Both reserve rights. See [source notes](references/source-notes.md).

Both chains’ robots.txt files exclude hidden menu paths outside this lookup.
