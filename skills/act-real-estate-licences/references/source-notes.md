# Source notes

- Primary owner: Access Canberra
- Primary source: https://www.data.act.gov.au/d/rggi-3jr9
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Both ACT Data views name Access Canberra and declare CC BY 4.0.
The fixture selects public, non-personal fields from two corporate
licences. The [assistant register](https://www.data.act.gov.au/d/dmhu-fwjg)
does not have the agent class or organisation columns.

Check the view title, fields, attribution, licence and rowsUpdatedAt
before each lookup. Updates appeared daily at verification. Wait one
second between requests under the portal crawl delay. Compare an exact
number count against the records. Reject 100 or more rows and any count
mismatch. Blocked requests return an error.

Read DD/MM/YYYY from the data endpoint. The metadata samples can display
dates differently. Blank or malformed dates remain unknown. If the issue
date follows expiry neither is reported. The same number can occur more
than once and across different licence types. There is no status field.
