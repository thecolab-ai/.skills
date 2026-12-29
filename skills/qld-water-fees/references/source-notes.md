# Source notes

- Primary owner: Queensland Department of Local Government, Water and Volunteers
- Primary source: https://www.data.qld.gov.au/dataset/rdmw-fees-external-publishing
- Data licence: Creative Commons Attribution 4.0
- Declared outbound hosts: www.data.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

[Catalogue metadata](https://www.data.qld.gov.au/api/3/action/package_show?id=rdmw-fees-external-publishing)
identifies a single annual resource. The description gives the financial
year (`latest_data`). The CSV modification date has no explicit zone and
may precede July. Reject a different year and warn on files over 400 days old.

Verify the resource ID, licence, checksum and columns. Read quoted multiline
descriptions and thousands separators. Exclude both sides of duplicate
product IDs before filtering. The fixture converts nine rows of the
department's 2026–27 file to JSON under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

A file with a header and no rows exits 6, even if its checksum matches. It does not
say that there are no fees.
No match in a populated file exits 2, or 6 if skipped rows
could match.
The portal redirects each download to its file store under the same resource ID and
file name. Any other destination exits 6.
