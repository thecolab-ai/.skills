# Source notes

- Primary owner: Yarra Trams
- Primary source: https://yarratrams.com.au/planned-disruptions
- Data licence: Yarra Trams copyright, personal non-commercial use only
- Declared outbound hosts: yarratrams.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The page presents the monthly tables together without paging. A notice
starting in one month can extend into another. Route searches cover every
table, including earlier starts. Route numbers come from the same page’s
route guides and notices. Blank time cells do not imply all-day service.

`meta.latest_data` is the latest verified end date on the full calendar,
independent of filtering. The site gives no update time for these tables.
Retrieval is UTC. Single dates without a year use the section heading.
Unclear dates and weekday mismatches are reported as skipped rows.
Intact tables with no data rows return no notices and leave disruptions unknown.
An unmatched filter on partially readable rows fails with exit 6. Outside published
months, only a matching span can verify a date query. Otherwise the command
returns exit 2. A verified empty match covers only the published tables.
The fixture uses the calendar layout with synthetic event information.
