---
name: nz-south-island-waves
description: "Read recent New Zealand South Island Waves buoy observations by station, including sea surface temperature, significant wave height, periods and direction. Raw readings with time, quality flags and gaps. No forecasts, tide predictions or boating safety advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "tasman,nelson,marlborough,west-coast,canterbury,otago,southland"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "South Island Waves"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://southislandwaves.co.nz/"
  thecolab.allowed_domains: "southislandwaves.co.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# South Island wave buoys

Use [South Island Waves](https://southislandwaves.co.nz/) for raw observations
over the last six hours. The site timed out on a cloud server. Run from a
home connection if needed.

```bash
python3 skills/nz-south-island-waves/scripts/cli.py "Tasman Bay"
python3 skills/nz-south-island-waves/scripts/cli.py Timaru --json
python3 skills/nz-south-island-waves/scripts/cli.py 33135 --json
```

- Give a unique, case-insensitive substring of a station label or its
  numeric download ID. An ambiguous or unknown query lists eligible
  stations. Only enabled, non-drifting stations with public downloads
  requiring no details are eligible. This does not imply fresh data.
- Report station and device, UTC times, source URL, retrieval time,
  significant wave height in metres, peak and mean periods in seconds,
  and sea surface temperature in °C where present. Peak and mean
  directions indicate where waves come **from** in degrees relative
  to north. See [Wave Parameters](https://southislandwaves.co.nz/?page_id=101).
- Report the raw quality flags alongside their values. Their meanings
  are unverified. Null means unknown. Do not substitute older
  temperatures for missing readings in the latest row.
- Include coverage and skipped rows, directory omissions and CSV width
  changes. One file, newest first, always partial. The CLI flags gaps
  over 90 minutes between readings and stale data after two hours.
  If stale, current conditions are unknown. An unmatched station exits 2.
  A file or directory that lists nothing exits 6, as do unreadable rows or
  stations with no verified match. Conditions are then unknown, not calm.
- The [project disclaimer](https://southislandwaves.co.nz/about/) describes
  free, unprocessed data that can include spikes. Accuracy and currency
  are not guaranteed. Never use as a safety or navigation assessment.

Credit South Island Waves and retain station download terms. Where the
publisher specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
acknowledge the University of Canterbury. No blanket reuse licence assumed.
See [source notes](references/source-notes.md).

The site’s robots.txt excludes WordPress administration and allows the public buoy and observation paths.
