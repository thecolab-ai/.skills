# Source notes

- Primary owner: Northern Territory Government
- Primary source: https://nt.gov.au/driving/management/speed-cameras
- Data licence: Copyright Northern Territory Government. Reuse restricted.
- Declared outbound hosts: nt.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

A single unpaged HTML table. No public structured export identified.
Check the heading, header references and complete response. latest_data
is dcterms.modified. No per-camera update date or refresh cycle is stated.
Reject page generation older than a day, allowing five minutes of clock
skew. Darwin is UTC+09:30 year round.

total_parsed is the usable camera count before local filtering. Null
description or published_status means unspecified. Isolated malformed
rows and duplicate camera numbers are named in skipped, counting each
withheld row separately. An empty partial search is inconclusive.

Exit 2 indicates invalid arguments, 4 blocked or rate limited, 5 network
failure and 6 changed layout, stale response or no usable rows. Examples
in the offline fixture are invented due to restricted reuse.
