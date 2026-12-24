# Source and checks

- Authentication: none
- Last verified: 2026-12-23

The [dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/e-mobility-trip-numbers)
states the monthly coverage, update date, next due date and licence. The
[full export](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/e-mobility-trip-numbers/exports/json?limit=-1)
must match the metadata row count. The fixture retains December 2024 to
March 2025 from that export under CC BY 4.0, © Brisbane City Council 2026.

The CLI flags stale data past the due date or when coverage ends over 62
days ago. It skips both copies of a duplicate month and rows with unreadable
counts. An explicit zero remains zero. The agreement flag compares the two
device counts with the published combined figure. The source does not
explain the March 2025 difference.

Exit 2 indicates invalid input or a period outside coverage, 4 blocked or
rate limited, 5 unavailable and 6 unverifiable data. No pagination is needed.
