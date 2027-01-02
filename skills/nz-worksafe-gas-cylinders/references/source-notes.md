# Source notes

- Primary owner: WorkSafe New Zealand
- Primary source: https://www.worksafe.govt.nz/tools-registers-resources/registers/records-of-cylinders-fittings-and-containers-for-gases-under-pressure/
- Data licence: WorkSafe copyright. "Material may be reproduced free of charge in any format or media without requiring
  specific permission", if accurate, not misleading, and with source and copyright acknowledged. Third-party material is
  excluded. https://www.worksafe.govt.nz/about-us/about-this-site/copyright/
- Declared outbound hosts: www.worksafe.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-30
- robots.txt disallows `/search`, `/admin/` and `/security/`. None of those are used.

- Seven workbooks, linked from the records page. Ids in the links can change, so links are found by file name each time.
  - Record of gas cylinders: 2,034 LAB entries, title date 4 November 2026.
  - Public record of special gas cylinders: 2,194 rows, title date March 2025. 77 numbers have more than one entry.
  - Approved LPG cylinder fittings: 160. No date shown, last saved 2 September 2026.
  - Inspection agencies: 36 active and 117 inactive rows, updated July 2026. Many marks are pictures and come back as null.
  - Approved cylinder standards, withdrawn cylinder standards and fitting standards: 173 entries, last saved 29 February 2024.
- Numbers and dates were checked against a second reader (openpyxl) over about 104,000 cells. The only difference is a bogus
  1900 date, which is returned as null.
- `1001-01-01` is WorkSafe's placeholder. One serial number was turned into a date by the spreadsheet and cannot be recovered.
- Manufacture dates in the special record are nearly all the 1st of a month, so read them as a month.
- One special row has no number, only a date and "to LABDEC1801". It is searchable and returned with a null number.
- One comment says a serial number was struck through. The present file has no struck-through text, only the comment.
- Not covered: the workbook of manufacturers' marks (pictures), and the separate register of test stations.
