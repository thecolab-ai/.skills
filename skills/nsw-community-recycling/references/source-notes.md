# Source notes

- Primary owner: NSW Environment Protection Authority
- Primary source: https://www.epa.nsw.gov.au/Your-environment/Recycling-and-reuse/household-recycling-overview/find-crcs-or-hcco
- Data licence: CC BY 4.0 unless excluded
- Declared outbound hosts: www.epa.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The public finder embeds one JSON array in data-crc-pins. The CLI ignores
the separate CleanOut array. It checks the page ending, date, listing
IDs and required fields before filtering locally. No separate publisher
count is available. inventory_count counts the pins on that page.
GeoJSON uses the EPA location longitude and latitude. Site notes retain
visible text with line breaks instead of HTML.

latest_data is the page update date in NSW (Australia/Sydney). There is
no published update schedule here. The CLI rejects future dates or pages
older than 366 days. retrieved_at is UTC. The fixture contains two
trimmed entries, attributed as in SKILL.md.

Exit 2 means invalid filters, no matches or offset outside results, 4
blocked or rate limited, 5 a network outage and 6 changed or stale data.
