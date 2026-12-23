# Calendar source

- Authentication: none
- Last verified: 2026-12-23
- [Brisbane City Council calendar metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/bin-collection-calendar)

meta.latest_data is data_processed. The CLI rejects processing times older
than 48 hours and next bin dates outside today through 14 days ahead. The
council publishes date fields. Grouped records encode these dates at midnight
UTC. The calendar day is preserved with no hour inferred.

The API groups by the exact filters, weekday and five council dates.
meta.total_count counts schedule groups and meta.properties sums their
record counts. A response at the 100-group limit or with inconsistent
counts fails closed. No pagination or address export is needed. A bare
number matches only properties without a house number suffix.

Exit 2 indicates input errors or no match, 4 blocked or rate limited, 5
unavailable service and 6 stale or malformed data. Fixture from Brisbane
City Council, CC BY 4.0, grouped by street and schedule.
