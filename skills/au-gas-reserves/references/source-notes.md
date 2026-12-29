# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBReservesAndResources.csv
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

See the [AEMO data submission guide, section 4.19](https://www.aemo.com.au/-/media/files/gas/natural_gas_services_bulletin_board/site-content/gbb-documents/guides-and-procedures/bb-data-submission-guide.pdf).
Select the latest effective date up to retrieval for each interest,
breaking ties by version time. Trim surrounding spaces from interest IDs
before comparing versions. Exclude future-only interests. Skip identical
duplicates. Withhold an interest if identity or chronology is unreliable.
Allow five minutes of clock skew for submission times. latest_data is the newest selected version
time. The file has no independent issue date. Flag effective dates more
than 366 days old and warn for a file with no recent effective submission
version within that window. Figures may decrease across 1P through 3P.
Preserve those values and identify the affected category.

The maturity, minimum and maximum date fields for 2P and 2C, expected
2C barriers and resource estimate method come from the selected version.
Preserve the reported date precision and literal N/A. Blank context is
null and does not change quantity coverage. Conflicting context for an
otherwise identical submission makes the interest unverifiable.

paging_complete means one CSV scanned to EOF. There is no independent
control total. file_rows counts submissions, total counts usable effective interests and
returned counts matching interests. Coverage outside the file is unknown.
The fixture keeps 12 submissions for eight interests, blanking unused
columns including preparer information.

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.
