# Source notes

- Primary owner: Medsafe
- Primary source: https://medsafe.govt.nz/compliance/pharmacy-licence-register.asp
- Data licence: Crown copyright. Acknowledge Medsafe. Commercial use requires written permission.
- Declared outbound hosts: medsafe.govt.nz
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the Pharmacy Licence Register landing page and check its register
date and link before fetching the [Excel extract](https://medsafe.govt.nz/compliance/PharmacyLicenceRegister.xlsx).
The workbook path is stable. A file's modification time can differ from
the update date on the page. Return each separately. Medsafe states a
monthly cadence. The 31-day warning is a local check.

The extract is a single visible sheet with a five-column Excel table.
Check the table range against worksheet dimensions, sequential rows and
cell addresses. Preserve the operator and premises separately. Health NZ
region cells can be empty, and a district can have multiple region labels.

The HTML fixture trims the link and date from the Medsafe website.
The tests recreate the observed table headings with synthetic entries
in memory. No real premises data is bundled.
