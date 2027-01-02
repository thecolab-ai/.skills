---
name: newcastle-da-exhibitions
description: "Look up City of Newcastle, NSW, Australia development and modification applications in the On Exhibition feed by address, proposal, application number or notification date. Shows proposed work and published periods, including outdated entries. Cannot confirm submission availability or decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.place: "newcastle"
  thecolab.category: "housing-and-property"
  thecolab.source_owner: "City of Newcastle"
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
  thecolab.source_url: "https://services-ap1.arcgis.com/CNeUPE1voVc22gNk/arcgis/rest/services/Development_Applications_On_Notification_view/FeatureServer/0"
  thecolab.allowed_domains: "services-ap1.arcgis.com"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Newcastle development applications on exhibition

Read the City of Newcastle (NSW) On Exhibition view. Use this for published
notification periods and proposal descriptions. **The view can include expired
periods and old records. Whether submissions are open is unknown.**

```bash
python3 skills/newcastle-da-exhibitions/scripts/cli.py --json
python3 skills/newcastle-da-exhibitions/scripts/cli.py --on today
python3 skills/newcastle-da-exhibitions/scripts/cli.py --proposal subdivision --json
```

- With no filters, return the whole view, earliest finish first. Use
  `--on YYYY-MM-DD` or `--on today` to keep periods spanning a Sydney
  calendar day (AEST/AEDT, inclusive). No cutoff times are published here.
  This single snapshot cannot establish historical or future coverage.
- Combine with `--address` for part of a primary property address or
  `--number` for a full application file number (a space after DA or MA
  is optional). Use `--proposal` for text in the description of works.
  Filters ignore case and accents and must all match the same record.
  The address can include a comma before the suburb. Common abbreviations
  such as Rd and St work with or without a following suburb.
  A verified empty feed succeeds. A filter miss on a populated feed exits 2.
  Neither establishes that no application exists.
- Quote the application number, proposal, dates, source and sync time.
  Include `affected_land` for lot and plan enquiries when published.
  Preserve `ended_before_today` and `stale` (sync over 72 hours old) even
  when a record matches the date filter. The layer appears to store
  `sync_date` as Sydney wall time. The CLI converts it to UTC using the
  AEST or AEDT offset on that date. `latest_data` is the newest readable
  sync before filtering. Retrieval times are also UTC.
- `total` counts all view records, `returned` counts matches and
  `paging_complete` covers the source response only. If `partial` is true,
  report `skipped_count` and the unreadable records listed in `skipped`.
  No applicant details, maps, decisions or submissions.

The [City of Newcastle ArcGIS item](https://www.arcgis.com/home/item.html?id=a02f9c0f12024779beb5f6cd2fd70a1a)
has public read access and no stated data licence. Commercial reuse rights
are unknown. See [source notes](references/source-notes.md).

ArcGIS returned HTTP 403 for robots.txt, so the map host's crawler rules could not be verified.
