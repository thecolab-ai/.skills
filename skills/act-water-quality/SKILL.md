---
name: act-water-quality
description: "Look up dated Australian Capital Territory recreational water quality labels for swimming and boating at Canberra lakes and rivers, plus dog swimming areas. Excludes Lake Burley Griffin, drinking water and live safety judgements."
license: MIT
compatibility: "Requires Python 3.10+, Australia/Sydney timezone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.place: "canberra"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "ACT Government, City Services"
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
  thecolab.source_url: "https://www.cityservices.act.gov.au/public-land/public-spaces-and-facilities/waterways/water_quality_in_our_lakes_and_ponds"
  thecolab.allowed_domains: "www.cityservices.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT recreational water quality

Read the [ACT City Services water quality tables](https://www.cityservices.act.gov.au/public-land/public-spaces-and-facilities/waterways/water_quality_in_our_lakes_and_ponds)
from this skill’s directory. Prefer one full lookup and filter locally.
Allow at least 20 seconds between requests to this host.

```bash
python3 scripts/cli.py --json
python3 scripts/cli.py --search Tharwa
```

Search matches a site or group name fragment, ignoring case, accents,
quotes and commas. `map_url` and `site_url` are the published map and
ACT Parks links when present. The command does not follow them. Coverage
includes Lakes Ginninderra and Tuggeranong and the Molonglo, Murrumbidgee,
Paddys and Cotter rivers. Lake Burley Griffin is separately managed by
the [National Capital Authority](https://www.nca.gov.au/environment/lake-burley-griffin).

Lead with the report date and stale or partial warnings. Preserve both
contact labels verbatim. Swimming and boating can have different labels
at the same site. The dog swimming table has no separate update date.
Human testing does not assess risk to pets. Never infer safety or
permission from these labels, missing results or “Not tested”.

The [ACT Government](https://www.act.gov.au/environment/water/water-quality/checking-water-quality-in-lakes-ponds-and-rivers)
describes the published status as an indicator only. Conditions can
change after sampling. Refer to current warnings and local signs.
Include the source URL and UTC retrieval time. See [source notes](references/source-notes.md).

© ACT Government. The [copyright notice](https://www.cityservices.act.gov.au/copyright)
permits downloading, displaying, printing and copying in unaltered form
for personal or internal non-commercial use only. Other copying,
adaptation, publication, distribution or commercialisation requires
permission.

A header-only table makes the report partial. Report the affected group and leave its conditions unknown. A complete dated report with all required headers and no site rows exits 0, as does a search for a listed group with an empty table. A missed search with skipped rows exits 6.
