---
name: act-power-outages
description: "Find recent electricity outages in Canberra and the Australian Capital Territory by suburb or outage ID in the Evoenergy CSV. Includes planned and unplanned events, reported status, actual start and end, estimates, reasons and affected customers. No real-time supply check or gas outages. Australian network access may be required."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "energy-water-and-telecoms"
  thecolab.source_owner: "Evoenergy"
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
  thecolab.source_url: "https://www.evoenergy.com.au/api/sitecore/Outage/ExportOutages"
  thecolab.allowed_domains: "www.evoenergy.com.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Canberra electricity outages

Use the [Evoenergy outage page](https://www.evoenergy.com.au/Outages)
CSV download with Python 3 and the system Australia/Sydney time zone
database. The site can time out on overseas networks. Run from an
Australian connection if blocked.

Run from the skill folder. Add `--suburb` with an exact name to filter.
Use `--incident` for the whole outage ID. Combine filters to require both. Quote names or IDs containing spaces. Matching ignores case, accents, quote styles and dash variants. The published ID takes priority. If several IDs match a spelling variant, use the exact ID from the list. The default lists all valid CSV rows.

```bash
python3 scripts/cli.py
python3 scripts/cli.py --json
python3 scripts/cli.py --suburb "O’Connor" --json
```

- Report the type, status, published reason if supplied and customer count for the whole event. The file
  includes past events and may include entries missing from the map.
  Report incomplete coverage with `meta.skipped` and `meta.skipped_records`.
  A match or the absence of one cannot confirm supply to an address.
- Keep planned, expected and actual times separate. Quote actual end when
  supplied. A past estimate alone does not establish restoration.
  Missing times and counts are unknown. Times are interpreted as Canberra
  local time with daylight saving. The CSV omits offsets.
- `meta.latest_data` is the latest actual start or end among valid records.
  It is omitted if only planned times are available or the file lists no events.
  A complete header-only export returns no events and exit 0.
  Feed refresh time and coverage are unknown. Retrieval is UTC.
  [Source details](references/source-notes.md).

[Evoenergy copyright](https://www.evoenergy.com.au/Legal/Copyright)
permits private download and display only, subject to fair dealing.
Seek permission for other use or reproduction. Fixtures retain CSV
field names and formats with synthetic events.

Evoenergy’s robots.txt excludes /default.aspx and leaves the outage CSV accessible.
