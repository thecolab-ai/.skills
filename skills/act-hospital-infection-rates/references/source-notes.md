# Source notes

- Source: https://www.data.act.gov.au/d/namn-x5n9
- Domains: www.data.act.gov.au for the API, www.act.gov.au for the dashboard link only
- Authentication: none
- Last verified: 2026-12-23

The [ACT Health dashboard](https://www.act.gov.au/open/act-health-service-data-dashboard/infection-prevention-and-control) provides the denominator behind the table's “Number” unit and the hand hygiene audit frequency. The CLI keeps the source measure and unit alongside the dashboard unit. The fixture contains five published months including a reported zero.

A single bounded Socrata download is checked against the row count and latest row update. The CLI rejects more than 1,000 rows and mismatched totals. It lists skipped rows by position, reason and available measure, location and period and withholds conflicting duplicates. Missing locations in the selected month trigger partial coverage. Counts refer to all source rows and the returned selection.

Reporting months and July financial year boundaries use Australia/Sydney, including daylight saving. Portal update and retrieval times use UTC. Stale means the latest month of the selected series lags the ACT calendar by more than three months, a local warning threshold.

Invalid or unpublished filters exit 2, missing time zone 3, blocked or throttled 4, network failure 5, unverifiable table or no verifiable results in a damaged selection 6.

The robots.txt delays are one second between data portal requests, including separate runs, and 20 seconds for the linked ACT dashboard.

A verified empty rate table exits 0 with `results: []`. Unreadable data still exits 6.

On 26 December 2026 the two Socrata queries with `$where=1%3D0` returned `[{"count":"0"}]` and `[]`. The empty fixtures preserve both replies. The unfiltered resource had 160 rows.
