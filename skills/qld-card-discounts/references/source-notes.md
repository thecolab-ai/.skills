# Source notes

- Authentication: none
- Last verified: 2026-12-23

The [monthly Queensland Government directory](https://www.data.qld.gov.au/dataset/business-discount-directory)
lists a [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) licence.
The trimmed fixture uses CSV headers and public business rows
from the two downloads plus selected resource metadata. Tests calculate new
checksums for these subsets.

Read the [CKAN package](https://www.data.qld.gov.au/api/3/action/package_show?id=business-discount-directory)
for the current dated CSV URL using the stable resource ID. Only the selected
file is downloaded. Check its checksum against the catalogue before parsing.
Filtering is local, with no pagination. The portal also lists older formats.

- `latest_data` uses the calendar date from resource `last_modified`, which
  has no explicit zone. This is a file date. Offer dates and venue verification
  dates are unknown unless included in the text. Warn after 62 days, and flag
  mentions of earlier four-digit years in offer text without inferring expiry.
- `total` includes all entries in the file before scheme and text filtering.
  `paging_complete` indicates a fully read file. `partial` indicates unreadable
  records, identified by 1-based data row after the header. Repeated entries
  and spelling differences are preserved. Website strings are unverified.
  Phone numbers and coordinates are omitted. Coordinates can be missing
  or inconsistent with the address.
- A checksum-verified file with a header and no entries exits 0 with no results.
  Bad input or no match in a populated file exits 2, blocked or rate-limited 4, unavailable 5,
  invalid or incomplete data 6. No readable matches with skipped rows is
  inconclusive and exits 6. JSON errors have empty results.

The portal’s robots.txt excludes /api/ and temporary attachment paths from crawling and asks for 10 seconds between requests.

The portal redirects each download to its file store under the same resource ID and
file name. Any other destination exits 6.
