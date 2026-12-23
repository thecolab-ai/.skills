# Melbourne outdoor facilities

- Authentication: none
- Last verified: 2026-12-23
- [Council dataset catalogue](https://data.melbourne.vic.gov.au/api/explore/v2.1/catalog/datasets)

The selected inventory's JSON export is checked against the catalogue's
records_count before filtering. The fixture contains one selected record
from each inventory, City of Melbourne, CC BY 4.0 as linked in SKILL.md.

latest_data is data_processed in UTC. The client rejects future timestamps
or processing more than 366 days ago. This cutoff is a client convention.
Individual equipment evaluations can be older and may be absent.
retrieved_at records the current fetch in UTC.

Exit 2 means invalid input, no matches or offset past the last match.
Exit 4 means blocked or rate limited, 5 a network outage and 6 changed,
stale or incomplete data. partial is true whenever this page contains
fewer records than the full set of matches.
