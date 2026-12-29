# Source notes

- Primary owner: NSW Environment Protection Authority
- Primary source: https://www.epa.nsw.gov.au/Your-environment/Recycling-and-reuse/household-recycling-overview/find-crcs-or-hcco
- Data licence: CC BY 4.0 unless excluded
- Declared outbound hosts: www.epa.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The public finder embeds one JSON array in data-crc-pins. The CLI ignores
the separate CleanOut array. It checks the page ending, date, listing
IDs and required fields before filtering locally. No separate publisher
count is available. inventory_count counts the pins on that page.
GeoJSON uses the EPA location longitude and latitude. Site notes retain
visible text with line breaks instead of HTML. Missing notes are null.
Warnings identify affected IDs and skipped malformed or duplicate rows.
The skipped list includes each position, name when readable and reason.
The embedded battery filter checks for the marker on its own line.
The EPA's Get Directions links are returned only for the published HTTPS
map short-link format. A null link means no recognised directions link.
An entirely unreadable directory fails.

latest_data is the page update date in NSW (Australia/Sydney). There is
no published update schedule here. The CLI rejects future dates and warns on pages
older than 366 days. retrieved_at is UTC. The fixture contains two
trimmed entries, attributed as in SKILL.md.

Exit 2 means invalid filters, no matches in a readable list or offset outside results, 4
blocked or rate limited, 5 a network outage and 6 changed or future-dated data.

Robots.txt excludes /search/ and does not disallow this directory.

An empty directory is unverified and exits 6. If rows were skipped and none of the readable rows match, the answer is unknown and the command exits 6.
