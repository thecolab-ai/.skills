# Source notes

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/travel-to-and-from-new-zealand/duty-free-shopping
- Data licence: Crown copyright, CC BY 4.0 with exceptions
- Declared outbound hosts: www.customs.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Two fixed public GETs, one per topic. The other page is
https://www.customs.govt.nz/travel-to-and-from-new-zealand/border-cash-report-and-stored-value-instruments-report.
No advertised refresh schedule. Both showed 9 July 2025 when verified.
The page timestamp has no offset, so retain the calendar date alone.

Fixtures excerpt the Crown text attributed in SKILL.md, omitting navigation,
graphics and unrelated sections. Retain the duty-free sections in order and
the cash overview plus three named panels. Require minimum paragraph and
list counts, matching threshold wording and explicit exclusions. Fail if
these change, including when a legitimate redesign requires rechecking.
Never substitute a fixture for unavailable data.
