---
name: au-parliament-sittings
description: "Look up the latest Australian federal parliamentary sitting calendar by date, chamber or event text. Find House and Senate sittings, estimates, budget dates and cut-offs. Scheduled dates only, excluding attendance and daily proceedings."
license: MIT
compatibility: "Requires Python 3.10+, Sydney time zone data and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "Parliament of Australia"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.aph.gov.au/About_Parliament/Sitting_Calendar"
  thecolab.allowed_domains: "www.aph.gov.au,static.aph.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian parliamentary sittings

Run from the repository root.

```bash
python3 skills/au-parliament-sittings/scripts/cli.py --json
python3 skills/au-parliament-sittings/scripts/cli.py --search estimates
python3 skills/au-parliament-sittings/scripts/cli.py --chamber senate --json
```

Use `--date YYYY-MM-DD` within the latest published calendar year for
all overlapping events. Search matches a substring of the summary or
description. A search for Senate also matches cut-offs.

Use `--chamber senate` or `--chamber house` for scheduled sittings,
including days when both houses sit. Use `--chamber both` to restrict
results to those shared dates. The `sitting_chamber` field identifies
the schedule label. These filters combine with date and text searches.
For estimates use text search alone to include standalone estimates.

Report scheduled dates in Canberra (Australia/Sydney) including both
endpoints, event wording, location if present and any skipped events.
Retain concurrent entries. A listed holiday or cut-off alone does not
indicate a sitting. An empty match says only that no readable event
matched. This calendar gives no assurance of proceedings or attendance.

Cite the file URL, calendar year and retrieval time. See
[source notes](references/source-notes.md) for timestamp meanings.
[Copyright](https://www.aph.gov.au/Help/Disclaimer_Privacy_Copyright#c)
is generally CC BY-NC-ND 4.0, excluding the Commonwealth Coat of Arms
and material otherwise noted. Attribute the author and Parliament of
Australia. The licence only permits non-commercial sharing in unmodified
form. For listed bots, robots.txt disallows automated access to this path;
check that your use is allowed.
