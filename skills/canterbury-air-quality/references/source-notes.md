# Daily summary

- Primary source: https://www.ecan.govt.nz/data/air-quality-data
- Authentication: none
- Last verified: 2026-12-26

The public page loads one HTML table from its airPollutionList endpoint.
There is no pagination. The unlinked Christchurch row covers the airshed.
Linked names identify individual monitors. Filtering is local. The total
includes both types of row. The fixture uses synthetic values in the
council table format.

The date printed for yesterday becomes `meta.latest_data`. Warn when
the table predates yesterday in Pacific/Auckland (NZST or NZDT). The event
columns are labelled “this calendar year” without a separate as-of date.
`meta.partial` flags returned rows with unknown fields or invalid readings
anywhere in the table, or an omitted location. The total includes skipped
rows. Unreadable locations, site links or rows with missing cells are
identified by location or row number. A miss with skipped rows is an error. The `unknown` list names missing fields for each
row. A changed unit, no usable requested values or unavailable
source produces an error.

Environment Canterbury robots.txt excludes /search, which this lookup avoids.
