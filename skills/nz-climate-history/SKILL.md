---
name: nz-climate-history
description: "Observed weather history at New Zealand stations from NOAA, no key: daily rain and maximum, minimum and mean temperature at 15 stations, some back to the 1940s, and hourly temperature, humidity, wind and rain reports at about 50, including Queenstown, Dunedin, Nelson, Hamilton and Napier. Use for how cold it got last winter, the temperature on a past date, or how much rain a station recorded. Always shows how many days have data. Not a forecast, not live conditions (records lag 1 to 2 weeks), and not every town; use nz-point-weather for forecasts or a modelled value anywhere."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NOAA National Centers for Environmental Information"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily"
  thecolab.allowed_domains: "www.ncei.noaa.gov"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ climate history

Return what NOAA holds for a station, always with the number of days that have data.

```bash
python3 skills/nz-climate-history/scripts/cli.py stations --lat -45.03 --lon 168.66 --limit 5
python3 skills/nz-climate-history/scripts/cli.py stations --search auckland --json
python3 skills/nz-climate-history/scripts/cli.py daily --station NZ000093844 --from 2026-11-01 --to 2026-11-30
python3 skills/nz-climate-history/scripts/cli.py daily --station NZM00093110 --from 2025-01-01 --to 2025-12-31 --summary --json
python3 skills/nz-climate-history/scripts/cli.py hourly --station NZM00093831 --from 2026-06-01 --to 2026-08-31 --summary
```

1. Find a station with `stations`. It lists daily and hourly records separately,
   with the first and last date of each. The hourly list is for one `--year`.
2. Use `daily` where the station has a daily record, for any length of time.
   Use `hourly` for other places or times of day, up to 366 days at once.
3. `--summary` leaves out the rows. To compare periods, run each one and quote both
   day counts.

## Say this with the answer

- **Give the day count with every figure**, such as "8.4 mm on the 3 of 365 days
  that have data". Missing days are null. They are unknown, never zero.
- **Rain records have large gaps since 2025.** Auckland's has 3 days in 2025 and 18
  in 2026 to 9 December. Kaitaia's rain stops in 1998. The span shown by `stations`
  hides gaps like these.
- **Say when rain covers part of a day only.** `part_day_dates` lists those days. The
  total, and the highest day, can then be too low.
- **Mention `reported_but_not_used`.** Values that failed NOAA's checks, and rain
  zeros NOAA marks as uncertain, are left out of totals but listed. They can be
  real: Auckland's 238.5 mm on 27 January 2023, the day of the floods, is one.
- **Dates can look a day out.** Recent daily rain and mean temperature follow the UTC
  day, about midday to midday NZ time. Use `hourly` for "overnight" or "that evening".
- **Never add hourly rain reports together.** They cover overlapping periods, so the
  CLI gives no hourly rain total.
- **Say how much of the time hourly rain covers.** `summary.rain_reports` counts the
  reports and the hours their stated periods cover. Many stations report rain only
  every six hours, so `status` is often `partial` for rain alone; see
  `fields_with_hours_missing`. Hours not covered are unknown, not dry. The rain of a
  day's last hours is in a report timed at or after midnight. `reports_after_the_range`
  gives those, and a long one can include rain from the next day.
- Units: mm, °C, metres per second, hPa. Hourly rows have UTC and local time.

These records come from reports NZ stations share internationally. The official
record is Earth Sciences New Zealand's, and can differ. An unknown station, a
period with no data, a changed column or an unreachable source is an error.

## Terms

- Hourly (GHCNh): [CC0-1.0](https://www.ncei.noaa.gov/products/global-historical-climatology-network-hourly).
- Daily (GHCN-Daily): NOAA asks users to
  [cite the dataset](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc:C00861)
  and states no licence there, so results carry no licence field.

Answers are cached for a day. See [references/source-notes.md](references/source-notes.md)
for endpoints, quality flags and citation. Run `scripts/test_contract.py` offline
and `scripts/smoke_test.py` for live checks.
