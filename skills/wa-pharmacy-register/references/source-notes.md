# Source notes

- Primary owner: Pharmacy Registration Board of Western Australia
- Primary source: https://pharmacyboardwa.com.au/premises-register/
- Data licence: © PRBWA 2025. All Rights Reserved.
- Declared outbound hosts: pharmacyboardwa.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One HTML response contains all premises rows before browser pagination.
The page printed 23 December 2026 as the generation date and contained
715 premises during verification. The register gives no revision date for
a particular address. Treat a future generation date as an error.

Require one row group and count rows and cells across the whole table.
Check all five headings. Read only the first and last cells for output.
The first has the trading name, optional shopping complex, street,
locality and postcode, then a telephone line. Some telephone values and
state labels are blank. Conditions cells read Yes or are blank.
The fixture retains a trimmed structure with invented values.
See SKILL.md for the Board's copyright notice.
