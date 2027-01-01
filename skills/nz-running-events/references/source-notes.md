# Source notes

- Primary owner: NZ Running
- Primary source: https://www.nzrunning.co.nz/events
- Data licence: © NZ Running. Personal, non-commercial links with attribution.
- Declared outbound hosts: www.nzrunning.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET to the public HTML calendar. The site's JSON-LD preview is shorter
than its ItemList count. Read only the full events array from embedded
rendering data, require the count to agree and reject duplicate links.
Use currentEdition dates and status, with event-level venueName and surface. Retain race names as displayed because
distanceMeters can be zero for timed races. Never infer distances. A
calendar of past dates fails. No page revision timestamp is available.

https://www.nzrunning.co.nz/robots.txt permits assistant reading and citation of public pages but excludes /wp-json/, /search/ and /api/. https://www.nzrunning.co.nz/terms-of-use
restricts redistribution of content and compilations. The fixture keeps
the trimmed public field structure, with example names and identifiers
in place of listings. No descriptions, media or calendar export.
