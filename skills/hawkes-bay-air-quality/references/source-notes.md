# Station summary

- Primary source: https://data.napier.govt.nz/regional/hbrc/enviro_data/airquality/table.php
- Authentication: none
- Last verified: 2026-12-23

The regional council embeds the Napier-hosted table tab. It shows two
complete daily tables followed by weather data, which is excluded.
The council identifies Marewa Park with Napier, St Johns with Hastings
and Awatoto AQ with Awatoto. The CLI joins by station name, then filters
locally. The fixture retains public station identifiers and layout with
invented measurements and dates.

Dates are day-month-year. Age is the difference in calendar days from
today in Pacific/Auckland (NZST or NZDT). Older than yesterday is flagged
stale by this skill. Future stamps and invalid values are unknown.
`meta.latest_data` is the latest usable date among returned measurements.
`total` counts stations across the two tables. Stations on the council list
absent from both appear in `missing_sites`. A missing table or no usable
requested measurements fails the lookup.
