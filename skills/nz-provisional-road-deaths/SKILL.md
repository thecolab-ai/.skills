---
name: nz-provisional-road-deaths
description: "Read New Zealand provisional road deaths reported to the Ministry by Police, updated daily. Compare the same year-to-date period by region, crash month, role, age, gender or road type, or look up holiday road tolls by region, role or gender. For crash records and annual CAS statistics use nzta-crash-data-nz."
license: MIT
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "transport"
  thecolab.source_owner: "Ministry for Cities, Environment, Regions and Transport"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://mot-analytics.gitlab.io/safety/fatals-reporting/HTML_publish_website.html"
  thecolab.allowed_domains: "mot-analytics.gitlab.io"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ provisional road deaths

Run with Python 3.10+ from the skill folder. These [Ministry reports](https://www.transport.govt.nz/statistics-and-insights/safety-road-deaths) count people who died, **not fatal crashes**. They are provisional Police notifications and can change. Quote the report, exact period, area, update time and UTC retrieval time.

```bash
python3 scripts/cli.py ytd --by role
python3 scripts/cli.py ytd --region Auckland --json
python3 scripts/cli.py ytd --region Waikato --by road --json
python3 scripts/cli.py holidays --json
python3 scripts/cli.py holidays --region Auckland --json
python3 scripts/cli.py holidays --by role
```

- `ytd` compares 1 January through the same day and month in each displayed year. The current day may be incomplete. Choose `--by month` (crash month, default), `role`, `age`, `gender` or `road` (road type and posted speed limit in km/h). The source omits all-zero rows. Quote only published groups. `meta.totals` sums displayed rows by year for the selection.
- Omit `--region` for national coverage. Region names must match, ignoring case, macrons and apostrophes. Slashes and dashes match spaces. Police districts and local body areas are separate geographies outside this lookup.
- `holidays` returns the national summary by default. Choose one breakdown with `--by region`, `--by role` or `--by gender`. Use `--region NAME` alone to select one region. Detail tables can show different periods, including an earlier Christmas. Never fill gaps with zero. Christmas–New Year spans two years. Other holidays are labelled by calendar year. Use the printed periods even around rollover. The source marks live period-to-date figures in red, returned as `marked_period_to_date` for each holiday. Detail rows inherit this marker from the national summary. Unmarked figures can still change. Period lengths vary. An absent period is unknown.
- `meta.total` counts returned rows. Report `meta.skipped_count` and `meta.skipped` for partial data. Treat any totals then as subtotals of readable rows. `latest_data` is the report update, assumed Pacific/Auckland. Interrupted or changed reports fail. Reports over 36 hours old carry a warning. See [source notes](references/source-notes.md).

For annual crash statistics or individual CAS crashes use `nzta-crash-data-nz`. Do not infer risk or cause from counts.

## Reuse

The Ministry's [copyright and disclaimer](https://www.transport.govt.nz/footer/disclaimer) permits reuse of Crown material on its website under CC BY 4.0 with attribution to the Ministry of Transport. Other material may require permission. The embedded reports have no separate licence statement verified here. Check rights before redistribution. The report host returned HTTP 403 for robots.txt so crawler rules are unknown.
