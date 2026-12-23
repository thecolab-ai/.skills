# Metro Christchurch

- Primary owner: Metro Christchurch (Environment Canterbury)
- Primary source: https://www.metroinfo.co.nz/timetables/updates/
- Data licence: [Metro website copyright](https://www.metroinfo.co.nz/copyright-2/)
- Declared outbound hosts: www.metroinfo.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET retrieves the route selector and all route groups. The parser
checks each group against the selector and verifies the Starts and Ends
columns, the number of notice bodies and unique timetable anchors before
applying the local route filter. A missing board, no readable notices,
unexpected date format or pagination fails with code 6. Blocks and rate
limits exit 4, upstream outages exit 5. JSON errors have empty results.

Each row keeps the group's timetable anchor, roadworks or service change
text and any links embedded in the notice. Source dates describe the
advertised change. No issue time or update frequency is assumed.
The [developer feeds](https://www.metroinfo.co.nz/about/developer-resources/)
have separate terms and access requirements. This skill uses only the
public web page. The fixture retains trimmed HTML structure with synthetic
notice text, dates and links to avoid redistributing Metro notices.
