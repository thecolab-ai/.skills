---
name: act-engineers
description: "Look up a professional engineer in the Australian Capital Territory public register by registration number, name or engineering class. Returns recorded status, dates, verification and conditions. Excludes automatic mutual recognition and eligibility decisions."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "government"
  thecolab.source_owner: "ACT Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.data.act.gov.au/d/piuu-cqvu"
  thecolab.allowed_domains: "www.data.act.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT professional engineers

Search the [Engineers Public Register](https://www.data.act.gov.au/d/piuu-cqvu)
from Access Canberra. The register covers active registrations under the
Professional Engineers Act 2023 and excludes participants in Automatic
Mutual Recognition. A missing entry cannot establish eligibility to work.

```bash
python3 scripts/cli.py --name mac
python3 scripts/cli.py --name son --class civil --json
python3 scripts/cli.py --class "Fire Safety" --json
```

- Supply one or more filters. All must match. Use `--number` for the
  exact 11-digit register identifier, including any leading zeros. Use
  `--name` for a name fragment or `--class` for a single full discipline
  such as Structural. Text ignores case and repeated spaces. Searches run
  locally on the full public register.
- Keep same-name results separate. Report the identifier, name, all
  classes, dates in Canberra (Australia/Sydney), status, verification
  field and **full conditions** together. A missing condition is unknown.
  Never infer what work someone may perform.
- Give the source link, UTC snapshot and retrieval times, matched and
  total records. Report any partial coverage with skipped positions and
  reasons. Snapshots older than 72 hours carry a warning. See [source notes](references/source-notes.md).

© Australian Capital Territory, Access Canberra.
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Data filtered and reformatted, including display of date-only values.

The ACT data portal’s robots.txt asks for one second between requests.
