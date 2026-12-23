# Source notes

- Primary owner: MusicWorks Ltd
- Primary source: https://www.musicworks.co.nz/store-locations
- Data licence: Single copy for private, non-commercial use, see SKILL.md.
- Declared outbound hosts: www.musicworks.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET reads the embedded window.stores JSON array used by the public
directory. Ignore nearest-store and transient open flags. Check the full
array, unique branch links, seven weekday labels, special dates and update
timestamps before filtering. The publisher gives no independent count.
Branch update timestamps do not establish when holiday entries were revised.

Compare a branch's opening-hour rows and special dates with the linked
branch page. Stale holiday dates remain in the source even years later.
An empty array is used when no special hours are listed. The fixture
keeps only the relevant structure with invented store details and dates.
