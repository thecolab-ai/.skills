---
name: nz-disc-golf
description: "Find New Zealand Disc Golf (NZDG) sanctioned tournaments and leagues for a date, city or name with tier, format and Tour or Major labels. No live status, entry availability or scores."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "New Zealand Disc Golf"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://nzdg-crm.vercel.app/events"
  thecolab.allowed_domains: "nzdg-crm.vercel.app"
  thecolab.last_verified: "2026-12-26"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand disc golf tournaments

Read [New Zealand Disc Golf’s calendar](https://nzdg-crm.vercel.app/events).
Run from the repository root.

```bash
python3 skills/nz-disc-golf/scripts/cli.py --tour
python3 skills/nz-disc-golf/scripts/cli.py --on 2027-02-01 --search Auckland --json
python3 skills/nz-disc-golf/scripts/cli.py --search Roxburgh
python3 skills/nz-disc-golf/scripts/cli.py --search Major
python3 skills/nz-disc-golf/scripts/cli.py --on 2026-11-18 --search "Upper Hutt" --json
```

Omit filters for all current and future NZDG-approved listings. Use
`--on YYYY-MM-DD` for dates inside published ranges, including past events
still listed. Ranges include both ends. League ranges do not establish
round dates. Use NZ calendar dates (Pacific/Auckland). Search part of an
event name, venue, region, city, format or divisions label without case or macrons.
`--search Major` also matches events with the Major flag. Many locations
omit the region or venue. Tour filtering includes Majors marked as Tour.

Keep any exemption note. Report the listed tier and PDGA flag separately.
The `divisions` label (such as Pro-Am) does not confirm individual classes or entry.
Only NZDG dates are reported. Other calendars can differ, as seen for the
2027 Paradise Plates and Southern Smash. Include the source link and any
PDGA link. Current operation and entry status are unknown.

JSON includes all source and approved counts, match count, source URL and
UTC retrieval time. No update date, paging or independent total is given.
Coverage is partial. Invalid filters or misses exit 2, blocked or unavailable
sources 4 or 5, malformed data 6. An explicit date beyond published events is a filter miss.
Missing values and failed lookups mean unknown. Report any skipped events
in `meta.warning`. A miss with skipped events exits 6.
An unreadable divisions label leaves the event visible with a warning.
If it could explain a failed text search within the date and Tour filters,
the search exits 6.

© New Zealand Disc Golf. The site describes this calendar as public.
Its [privacy policy](https://nzdg-crm.vercel.app/privacy) is marked draft.
No open licence or commercial reuse grant was found. Check permission for
reuse. See [source notes](references/source-notes.md).

An empty events array or no remaining approved events returns a coverage warning. Missing events data or an unexpected page marker exits 6.
