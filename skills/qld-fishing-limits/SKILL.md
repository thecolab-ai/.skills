---
name: qld-fishing-limits
description: "Look up Queensland, Australia recreational fishing size and possession limits by species in tidal or fresh waters. Returns published tables, combined limits, exceptions and notes. Excludes commercial fishing and decisions about whether fishing is permitted."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "State of Queensland"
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
  thecolab.source_url: "https://www.qld.gov.au/recreation/activities/boating-fishing/rec-fishing/rules/limits-tidal"
  thecolab.allowed_domains: "www.qld.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Queensland recreational fishing limits

Run from the skill folder. Select `tidal` or `fresh` explicitly. Search by
part of a published species label or table heading, ignoring case.

```bash
python3 scripts/cli.py tidal "mud crab" --json
python3 scripts/cli.py fresh barramundi
python3 scripts/cli.py tidal snapper --json
```

- Show the relevant table and group, including shared limits, exceptions,
  boat and personal limits, area qualifications, notes and closure links.
  Keep different species separate. “Snapper” also finds other names.
- Preserve the source units. Possession limits include fish held at home
  and are not daily catch limits. A failed match means unknown. Never infer
  a default limit or permission to fish.
- Quote the page's update date, `meta.latest_data`, in Queensland local
  dates (AEST, UTC+10). Retrieval time is UTC. Flag updates older than 90
  days as potentially stale. The skill rejects dates over a year old.
- These tables do not cover every rule. Check current closures, protected
  species, marine parks, permits and local restrictions separately.

The State of Queensland publishes the [tidal](https://www.qld.gov.au/recreation/activities/boating-fishing/rec-fishing/rules/limits-tidal)
and [freshwater](https://www.qld.gov.au/recreation/activities/boating-fishing/rec-fishing/rules/limits-fresh)
tables. [Copyright terms](https://www.qld.gov.au/legal/copyright) specify
CC BY 4.0 unless otherwise stated. Retain the copyright notice, credit
the State of Queensland and identify extracts. Third-party and separately
licensed material is excluded. See [source notes](references/source-notes.md).
