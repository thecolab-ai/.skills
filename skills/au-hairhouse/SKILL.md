---
name: au-hairhouse
description: "Look up Australian Hairhouse salon prices by branch for haircuts, styling and colour. Preserve starting prices and POA labels. Excludes piercing, quotes, appointments and national promotions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "shopping-and-food"
  thecolab.source_owner: "Hairhouse"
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
  thecolab.source_url: "https://www.hairhouse.com.au/store/sitemap.xml"
  thecolab.allowed_domains: "www.hairhouse.com.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Hairhouse salon menus

Look up one branch at a time. Find its URL name with `branches`, then use
that exact name for `menu`. Both commands accept `--json`.

```bash
python3 scripts/cli.py branches "Airport West"
python3 scripts/cli.py menu airport-west --service cut --json
python3 scripts/cli.py menu albury
```

- Omit the branch query for all store sitemap links. It searches part of
  a branch URL name, treating spaces as hyphens. The sitemap's timestamp
  describes the entry only. A link does not establish salon availability.
- `menu` reads one branch's published salon table. Optional `--service`
  matches part of a service name, ignoring case. Include the branch name
  and locality, service and qualifier with the source URL and retrieval
  time in UTC. Menus are undated. There is no confirmed update interval.
- Treat `from_aud` as a starting price in Australian dollars. POA means
  price on application and returns a null amount. No quotes, bookings,
  piercing services or estimates of additional charges.

JSON gives `meta` and `results`. Report `returned` out of `total` for the
single listing. Neither source has a next page. Exit 2 indicates invalid
input or no match, 4 blocked, 5 upstream unavailable, 6 missing branch
or unverified data. A failed menu lookup leaves all prices unknown.

See Website Terms & Conditions in the [Hairhouse help centre](https://www.hairhouse.com.au/pages/help).
The terms govern online sales, state Australian dollar pricing and
disclaim guarantees of website accuracy or completeness. No open reuse
licence was identified. See [source notes](references/source-notes.md).
