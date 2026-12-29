# Source notes

- Primary owner: Department of Health, Disability and Ageing via AIHW GEN
- Primary source: https://www.gen-agedcaredata.gov.au/resources/access-data/2026/october/list-of-aged-care-homes-and-branches-30-june-2026
- Data licence: AIHW CC BY 4.0 with exclusions. See SKILL.md.
- Declared outbound hosts: www.gen-agedcaredata.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

Use the Australia XLSX on the annual release page. The 2026 stocktake is
a fixed historical edition. The workbook Notes describe payment records,
physical locations, scope and possible retrospective changes. The national
AUS sheet has 5,439 records in five programs. Only 2,596 Residential Care
records qualify. Use RCH operational beds, never Total in-effect places.

The reader checks the sheet names, title date, selected headings, row
sequence, program totals and state totals before filtering. Column V gives
the 2023 local government area and W the organisation type. Unreadable
rows are identified before filtering. Missing program or state values
can explain count deficits only. Unexpected program or residential state
labels, an excess or a changed national row count fail verification.
When both V and W are absent throughout the sheet, the remaining verified
columns still support a partial answer with null area and organisation type.
An area filter in that case, or a miss with skipped records, exits 6. The workbook
ends with empty formatting rows. Unexpected counts or structure require
rechecking against the annual release. No paging. This directory omits
coordinates because the workbook does not establish a datum.

Fixture — selected fields of national rows 1, 4, 392 and 2103,
© Australian Institute of Health and Welfare, CC BY 4.0. Tests assemble a
small workbook with the two records renumbered consecutively.
