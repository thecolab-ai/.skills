# Source notes

- Primary owner: Horizons Regional Council
- Primary source: https://www.goconnect.org.nz/fares/fare-information
- Data licence: Horizons Regional Council copyright, see https://www.goconnect.org.nz/terms-and-conditions
- Declared outbound hosts: www.goconnect.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Horizons links to Connect as its bus information site. The Fare Information
page contains four HTML tables with the same four zone columns. Two carry
fare schedules with distinct start dates. The Adult Fare Cap table has no
date in its heading. Its base fare is reported as published. The fourth table
gives a start date for the revised weekly caps. Do not assign that date to
the preceding table or reconstruct caps by multiplication.

The parser checks all rows and columns, including both SuperGold footnotes.
It returns only the selected column and identifies the latest effective
date even before that tariff starts. No page modification date is available.
Missing sections, a new tariff layout or inconsistent start dates require
review. The fixture retains table structure with invented values and notes.
