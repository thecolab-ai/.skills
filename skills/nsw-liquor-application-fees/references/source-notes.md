# Source notes

- Primary owner: NSW Government
- Primary source: https://www.nsw.gov.au/business-and-economy/liquor-and-gaming/liquor-licensing/apply-manage/fees/fee-schedule
- Data licence: CC BY 4.0 with exceptions in SKILL.md
- Declared outbound hosts: www.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

This is the application schedule on page 2 of the NSW liquor licence fees guide. The other chapters cover different charges. All ten application tables are on this single page. latest_data gives the stated effective date. page_modified is the separate page revision. Flag effective dates over a year old.

The fixture keeps examples from all ten tables. Merge only leading label cells within a table and keep individual lines within each label. Group represents the untitled first column under Other authorisations. The multi-occasion catch-all row includes the preceding case to retain its conditions. A blank form cell or dash on a late fee is unknown.

JSON via scripts/provenance.py gives the full visible fee row count and returned count. Invalid filters or no match exit 2, missing timezone 3, blocked requests 4, network failures 5 and unverifiable schedules or no verified matches on a partial page 6.
