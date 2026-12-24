# LGA directory workbooks

- Source: https://www.lga.sa.gov.au/sa-councils/councils-listing
- Authentication: none
- Last verified: 2026-12-23
- [Locality list checked](https://www.lga.sa.gov.au/__data/assets/excel_doc/0016/1212901/List-of-Councils-by-Suburb-Locality-as-at-1-July-2026.xlsx)
- [Central contacts checked](https://www.lga.sa.gov.au/__data/assets/excel_doc/0035/650879/All-Council-Database-as-at-24-November-2026.xlsx)

Follow the unique dated link for the requested list. Dates come from the
LGA's filenames. Reject future dates and warn on files over 366 days old as a client
freshness check. The site requests a 20 second crawl delay. Reads are
sequential. The workbooks are unpaged.

The Full list sheet has 1,684 rows and no header. Check first and last
localities, both columns and length. Keep duplicate source rows. Use
only the contact sheet's organisation columns I–L, P, Q, S and T. Check
headers and 69 distinct organisations. A directory refresh changing the
roster size needs verification before updating these checks.

Prefix eight-digit switchboards with the listed 08 area code and preserve
1300 numbers without adding an area code. Preserve leading postcode zeroes.
Only known general mailboxes are included. Individual officer columns,
unrecognised inboxes and physical office fields are omitted. Counts,
dates and names can differ between files.

Fixture rows are trimmed extracts from the linked LGA workbooks, licensed
as described in SKILL.md. Run scripts/test_contract.py offline and
scripts/smoke_test.py for one live locality lookup.
