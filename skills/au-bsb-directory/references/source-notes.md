# Source notes

- Primary owner: Australian Payments Network Limited
- Primary source: https://auspaynetbsbpublic.blob.core.windows.net/bsb-reports/BSBDirectoryFullIncludingNPP.txt
- Data licence: © AusPayNet under Website Terms of Use.
- Declared outbound hosts: auspaynetbsbpublic.blob.core.windows.net, auspaynet.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

On AusPayNet's BSBLinks-PEHN page use the full TXT including NPP, one file with no paging.
The 1 December 2026 report had 17,336 entries. Checked the first-party file for a Sydney
entry, a Melbourne entry and a merger with a reference in the address column. The fixture
keeps the file layout with substituted directory values, report number and count to avoid
redistributing restricted data. See Website Terms of Use dated 25 August 2017.

Require 111 printable characters per line, header and trailer, a matching record count,
unique BSBs and position-specific stream flags. Reject future dates and warn on effective dates
older than 35 days against Australia/Sydney (a conservative local monthly freshness check).
JSON errors have empty results. Exit 2 for bad codes or codes absent from a populated file.
A file whose trailer confirms zero records exits 0 with no results. Exit 3 for missing zone data,
4 for access or rate limits, 5 for fetch errors, 6 for date or file validation failures.

AusPayNet’s robots.txt excludes /search/. The directory uses a separate storage host whose robots.txt returned HTTP 400.
