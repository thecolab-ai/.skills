# Source notes

- Primary owner: Queensland Department of Transport and Main Roads
- Primary source: https://www.data.qld.gov.au/dataset/boatsafe-training-organisations
- Data licence: Creative Commons Attribution 3.0 Australia
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[Catalogue metadata](https://www.data.qld.gov.au/api/3/action/package_show?id=boatsafe-training-organisations)
identifies a single CSV resource. Verify the resource ID, host, licence,
checksum and header before filtering. The publisher updates irregularly.
`latest_data` is the resource modification date with no explicit zone.
The filename may show an earlier date. There are no per-provider dates.
Flag files over 90 days old as potentially stale.

Count CSV data rows starting at one. Use the Website field for links.
The column called URL can contain street addresses. Omit street, phone,
coordinates and other unused fields. Preserve separate location rows
and both published licence flags. The six-row fixture retains only the
fields used, with unused cells blanked, from the 23 December 2026 TMR
file under [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

A checksum-verified file with a header and no rows exits 0 with no results. Current
approval stays unknown.
No match in a populated file exits 2, or 6 if the file is partial or stale.
The portal redirects each download to its file store under the same resource ID and
file name. Any other destination exits 6.
