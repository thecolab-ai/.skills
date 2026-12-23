# Online DA Data API

- Authentication: none
- Last verified: 2026-12-23
- [NSW Planning Portal dataset and data dictionary](https://www.planningportal.nsw.gov.au/opendata/dataset/online-da-data-api)
- [Public GET endpoint](https://api.apps1.nsw.gov.au/eplanning/data/v0/OnlineDA)

The API reads PageSize, PageNumber and a filters JSON object in headers.
The CLI checks returned counts, dates and council names. meta.partial means
this page covers only part of the match set. paging_finished means the
requested page was the last at retrieval. There is no snapshot guarantee.

latest_data is the maximum DateLastUpdated on this page. Historical applications
may have old updates. This field cannot establish the age of the feed.
Use lodgement date rather than submission date to reproduce the query.
Where the system lacks Australia/Sydney time zone data, the CLI conservatively
limits the end date to today in UTC.

Exit 2 covers invalid filters and no matches, 4 blocked or rate limited, 5
unavailable service and 6 unexpected schema or incomplete responses.
The fixture is a trimmed two-record Penrith extract with adjusted page metadata
from NSW Department of Planning, Housing and Infrastructure (CC BY).
