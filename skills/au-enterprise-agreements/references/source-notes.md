# Source notes

- Primary owner: Fair Work Commission
- Primary source: https://www.fwc.gov.au/work-conditions/enterprise-agreements/find-enterprise-agreement
- Data licence: Commonwealth copyright. Restricted reproduction.
- Declared outbound hosts: www.fwc.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The Commission links individual years under Browse details of all agreements.
Read /documents/agreements/resources/agreementsYYYY.xlsx directly. The
combined archive may lag the annual file. The 2020 and older layouts differ.

Check the worksheet name, dimensions, row sequence, column positions, year
and report generation date. The current report changes during the year.
Warn when an incomplete annual report ends over 45 days ago.
Use Australia/Melbourne for the current day. Historical lists are snapshots.
Blank cells and expiry dates before operative dates occur in the originals.

The fixture uses the trimmed annual layout, with invented agreement details.
The Commission's [copyright notice](https://www.fwc.gov.au/about-us/legal-and-freedom-information/about-website/copyright)
restricts reuse. See SKILL.md. The annual downloads returned HTTP 403 from
a cloud network and worked on a residential connection. An annual list without agreement rows fails verification with exit 6.
Invalid input, a miss in a populated report or an offset past the end exits 2, missing timezone 3, blocks 4, fetch failures 5 and changed or
inconsistent data 6. Malformed agreement rows and interior blanks are
listed in `skipped` and included in `report_rows`. An unverified miss on
a partial report exits 6. Treat errors as unknown.

The Commission’s robots.txt disallows /search/ and /documents/, including workbook downloads.
