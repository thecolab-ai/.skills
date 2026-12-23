# Queensland directory snapshots

- Authentication: none
- Last verified: 2026-12-23
- [Source](https://www.data.qld.gov.au/dataset/public-libraries)
- [Edition catalogue](https://www.data.qld.gov.au/api/3/action/package_show?id=public-libraries)

The CLI takes the highest named CSV year from the catalogue. It rejects
ambiguous editions and years more than two calendar years old. latest_data
is the resource last_modified timestamp as supplied, with no stated offset.
It does not indicate when individual branches last confirmed their hours.

One DataStore request can hold 1,000 records. The row count and distinct IDs
must agree with the reported total before filtering. directory_count includes
all entries and total_count counts matching fixed locations. Only selected
public contact fields are returned. The fixture trims the 2026 State Library
of Queensland directory to two branches (CC BY 4.0).

Exit 2 covers invalid filters and no match, 4 blocked or rate limited, 5
unavailable service and 6 malformed, incomplete or stale directory.
