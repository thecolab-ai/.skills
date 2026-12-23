# Source notes

- Primary owner: Queensland Health
- Primary source: https://www.health.qld.gov.au/clinical-practice/guidelines-procedures/diseases-infection/surveillance/reports/notifiable/weekly
- Data licence: CC BY-ND 4.0 unless otherwise indicated
- Declared outbound hosts: www.health.qld.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

The weekly report reads one unpaged UTF-16 XML file at
https://www.health.qld.gov.au/__data/assets/file/0027/628506/notifiable-cond-data.xml.
Its script displays ReportingStartDate then subtracts seven days per column,
uses YTDCurrent through ReportingEndDate and shows SnapshotDate separately.
The 21 December 2026 snapshot held 86 statewide conditions, 86 per HHS
(15 services), and 78 per PHU (13 units). Validate the whole roster before
selecting. Review any changes against the table. The 16-day freshness limit
allows one missed weekly refresh plus two days.

Checked statewide influenza, Metro North HHS RSV and Cairns PHU COVID-19
against the XML fields used by the report. The fixture retains a trimmed
schema with invented labels and counts. See SKILL.md for attribution and
the prohibition on distributing adaptations of copyright material.
