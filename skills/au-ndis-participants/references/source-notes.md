# Source notes

- Primary owner: National Disability Insurance Agency
- Primary source: https://dataresearch.ndis.gov.au/datasets/participant-datasets
- Data licence: CC BY 4.0 with exclusions and commercial linking restrictions
- Declared outbound hosts: dataresearch.ndis.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The September 2026 LGA and SA2 data rules on the listing describe active participants by latest residential address. Both downloads include multiple quarters. The fixture trims the listing and the two CSV files to selected rows and columns as published. © National Disability Insurance Scheme Agency 2013. See https://dataresearch.ndis.gov.au/copyright.

Resolve the CSV from its own dated section each time. Reject duplicate links, dates out of sync, unexpected columns, incomplete downloads and missing major jurisdictions. Skip malformed records and repeated copies. Omit both sides of conflicting duplicates. District filtering uses the published LGA service district and keeps individual LGA counts. Allow 5% for rounded file sizes. A complete row count is unavailable independently, so these checks cannot detect every upstream omission. The 185-day warning threshold allows a publication delay after the following quarter.

Check numeric SA2 codes for conflicting names or counts within each state and quarter. The same code can appear in more than one state. For example, the March 2025 file rows for 801031031 cover ACT and NSW separately.
