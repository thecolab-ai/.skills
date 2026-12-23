# Source notes

- Primary owner: Supercharge.info
- Primary source: https://supercharge.info/service/supercharge/allSites
- Data licence: No separate directory licence found
- Declared outbound hosts: supercharge.info
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

One unpaged JSON array supplies the directory. total_open_au counts
Australian OPEN entries before filtering and returned counts matches.
latest_opening is the newest opening date among matches, never a data
refresh date. Closed and proposed sites are excluded. Data comes from
community reports and may be outdated.

The fixture uses the field layout of a trimmed Supercharge.info allSites
record with fictional values. The linked forum terms describe attribution,
non-commercial and share-alike conditions for user contributions.

Invalid filters and empty matches exit 2. A blocked request exits 4 and
an unavailable source exits 5. Unknown Australian status codes, duplicate
open IDs or invalid fields exit 6.
