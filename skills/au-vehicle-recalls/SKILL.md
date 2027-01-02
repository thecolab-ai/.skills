---
name: au-vehicle-recalls
description: "Read Australian Government road vehicle and component recall notices. Filter the recent RSS feed by make or model text, or look up a REC number for model years, affected units, defects and hazards. Partial coverage only. No VIN check, repair status or safety verdict."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Australian Government Vehicle Recalls"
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
  thecolab.source_url: "https://www.vehiclerecalls.gov.au/"
  thecolab.allowed_domains: "www.vehiclerecalls.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian vehicle recalls

Use Python 3.10+ from the skill folder. No key is required.

```bash
python3 scripts/cli.py recent --limit 3 --json
python3 scripts/cli.py notice REC-006801
python3 scripts/cli.py notice REC-006209 --json
```

- `recent` fetches one [RSS window](https://www.vehiclerecalls.gov.au/recalls/browse-all-recalls/feed).
  Use `--title` for a local case-insensitive substring of the supplier and
  vehicle title. Results follow feed order. `--limit` is 1–50, default 10.
  Quote the newest publication timestamp, feed item count and returned
  match count. State that coverage is partial and freshness unknown.
  Missing titles do not rule out a recall. For other years or spellings
  link to [Browse all recalls](https://www.vehiclerecalls.gov.au/recalls/browse-all-recalls).
- `notice` takes REC- and six digits. Cite its URL and original publication
  date. Preserve the published model and year wording. Attribute defect
  and hazard descriptions to the notice. This is a field extract.
  Refer to the notice for identifying features, updates and actions.
  The CLI does not retrieve VIN lists, check repair status or determine
  whether a specific vehicle is affected or safe.
- Both accept `--json` for `meta` and `results`. Errors include `error`
  and exit non-zero. A blocked request or missing field leaves the answer
  unknown. See `references/source-notes.md` for dates, limits and tests.

© Commonwealth of Australia. The department's
[copyright terms](https://www.infrastructure.gov.au/copyright) permit
information use subject to the Copyright Act 1968. Acknowledge the rights
owner and reference the conditions on reproduction. CC BY 4.0 applies where
marked with the CC logo. No such licence is assumed for these notices.
