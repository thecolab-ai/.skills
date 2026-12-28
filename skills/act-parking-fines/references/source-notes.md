# Source notes

- Primary owner: Access Canberra, ACT Government
- Primary source: https://www.data.act.gov.au/Transport/Parking-Offences-and-Fines/dnuu-bn2s
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Socrata view dnuu-bn2s provides the update time and date range. Flag metadata or latest offences over 62 days old as a client freshness check.
Retrieve daily aggregates for one month. Verify against a separate count
of rows, non-null penalty amounts and summed infringements. Reject a full
5,000-row page or duplicate date, notice type, location and offence groups.
The fixture trims November 2026 to five daily groups with one null penalty.

The ACT data portal’s robots.txt asks for one second between requests.

The type filter matches the portal's `inf_type` column locally. Check
readable counts even on skipped rows. Each unreadable count must leave
room for at least one infringement in the source total. An out-of-month
date or inconsistent aggregate invalidates the response.

The two replies in `empty.json` are the aggregate and rows for January 2099 from the live resource. This out-of-range probe checks the response format only. The CLI still enforces published coverage. The source omits the ticket sum when no rows match.
