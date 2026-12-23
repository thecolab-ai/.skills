# Source notes

- Primary owner: Queensland Fire Department
- Primary source: https://publiccontent-gis-psba-qld-gov-au.s3.amazonaws.com/content/Feeds/BushfireCurrentIncidents/bushfireAlert_capau.xml
- Data licence: CC BY 4.0
- Declared outbound hosts: publiccontent-gis-psba-qld-gov-au.s3.amazonaws.com, www.fire.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [QFD incident page](https://www.fire.qld.gov.au/Current-Incidents)
links the CAP-AU XML. One GET retrieves a single EDXL distribution.
The [catalogue](https://www.data.qld.gov.au/dataset/queensland-fire-and-rescue-current-bushfire-incidents)
lists a 30 minute update interval. QFD also warns of a delay after warning
updates. No local cache. latest_data is dateTimeSent, the report timestamp.
Reject reports over 35 minutes old (five minutes of tolerance) or over two
minutes ahead. The individual CAP sent and expires fields can be much older.

Require an Actual QFD report with unique public message identifiers, one
info and area per alert, a valid circle, and named incident parameters.
Missing fields, unexpected messages, next-page links, bad dates and empty
reports fail with code 6. Input errors use 2, access refusals including
rate limits use 4 and network failures use 5. Treat failures as unknown.

tests/fixtures/listings.xml contains two trimmed QFD entries from the
23 December 2026 distribution, reformatted for testing under CC BY 4.0.
