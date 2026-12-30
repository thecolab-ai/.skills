# Regional summary tables

- Primary source: https://www.ecan.govt.nz/data/riverflow
- Authentication: none
- Last verified: 2026-12-23

Each region tab requests one complete HTML table under `RiverflowList/NORTH`
or `RiverflowList/SOUTH`. These are distinct from the RiverflowData path
excluded in robots.txt. Only the regional lists are fetched. A failed request
or malformed table fails the lookup. A valid but empty table leaves coverage
unknown. Return verified matches from the other table as partial, or fail
with exit 6 if no match can be verified. The fixture uses the column layout with
invented observations.

`total` counts supported gauges in the requested regions before local
filtering. `returned` counts usable matches and `excluded` counts omitted partner
rows. Each reading includes the source ID and water temperature (°C) where
published. The mean annual and 1 in 10 year flood columns are site reference flows
in m³/s. Blanks are unknown. Keep these separate from observations and forecasts.

`meta.latest_data` is the newest selected sample stamp as displayed.
Both sample and seven-day peak dates lack a year. For the sample, the
nearest matching date around retrieval in fixed NZST is used to estimate
`age_minutes`. An archive exactly a year old cannot be distinguished from
fresh data by this stamp alone. Three hours is the skill's stale flag
threshold, not an agency reporting schedule. Retrieval time is UTC.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.

Report omitted gauges by name and count, including missing identifiers, duplicate IDs and malformed readings.
