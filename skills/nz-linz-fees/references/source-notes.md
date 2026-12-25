# Source notes

- Primary owner: Toitū Te Whenua Land Information New Zealand
- Primary source: https://www.linz.govt.nz/products-services/landonline/landonline-fees-and-charges/survey-and-title-fees
- Data licence: Crown copyright, CC BY 4.0 unless otherwise specified
- Declared outbound hosts: www.linz.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the HTML schedule once. Compare the visible date with the machine date.
No fixed update interval is published. Reject future dates or a version before
the verified July 2026 update. Verify all six section headings, column labels,
row counts, amounts and survey notes before filtering. The sole observed blank
is the auto-registration / Landonline title resubmission cell. Never extend the
manual fee into that cell. Refresh the fixture and checks if rows change.

The fixture extracts the tables, notes and update date under CC BY 4.0.
Source and credit as in SKILL.md. scripts/test_contract.py runs offline,
scripts/smoke_test.py reads the live schedule. Exit 2 invalid or unmatched
query, 4 blocked, 5 unavailable or no response body, 6 changed or incomplete
schedule.

LINZ robots.txt excludes /search/, which this lookup avoids.
