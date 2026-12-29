# Rainfall summaries

- Primary source: https://www.ecan.govt.nz/data/rainfall-data
- Authentication: none
- Last verified: 2026-12-26

The public page loads one unpaged list per tab at RainfallList/NORTH and
RainfallList/SOUTH. The CLI avoids the RainfallData path excluded in
robots.txt. The fixture uses invented readings in the source layout.

`total` counts non-excluded rows before local filtering, including omissions.
`excluded` counts ESNZ and NIWA labels. `returned` counts usable matches.
Partial output lists unreadable or missing cells under `unknown`.
Across the requested regions, `meta.omitted` identifies gauges with
damaged labels, conflicting regions, missing or duplicate identifiers, shifted columns, no usable stamp or no readable figures.
The detail link comes from the gauge name anchor and is returned without fetching it.
Missing tables, unverified regions and searches with no usable match are errors.
If a region is identifiable but all its samples are unreadable, matches from the other region remain available with the omissions listed.
Unexpected links or extra controls beside the table also fail verification.

`meta.latest_data` is the latest selected sample label. The source omits
years. Age uses the nearest matching date around UTC retrieval in fixed
NZST. This cannot detect an archive exactly a year old. The skill flags
samples at least three hours old as stale. For older gauges, the calendar
day behind a relative column may be unclear. Keep that uncertainty.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.
