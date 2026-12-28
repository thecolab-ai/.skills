# Source notes

- Primary owner: University of Auckland
- Primary source: https://study.auckland.ac.nz/ords/r/uoa/catalogue/course
- Data licence: University of Auckland copyright. Private study or research only.
- Declared outbound hosts: study.auckland.ac.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27
GET the public catalogue course URL with p0_catalogue_term=99,
p0_catalogue_year and p6_code. Check the visible heading and version
footer against the course code. Read the Scheduled table, checking
the column headings, cell labels, requested year and unpaged footer.
A verified catalogue no-match returns an empty list. A missing or unverified schedule
exits 6. Malformed or repeated rows are skipped when other rows remain.
Read labelled conditions from the unpaged course requirements panel,
including link text in the encoded APEX component. Omit link targets
and separate advice sections. Withhold the panel if any condition
cannot be verified and retain the schedule with a partial warning.

Checked 2026 and 2027 listings, semester and quarter terms, and different
campuses. No fixed refresh cycle identified. The fixture uses trimmed
table markup with substitute values. See [reuse limits](../SKILL.md).
