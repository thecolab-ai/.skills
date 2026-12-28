# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/DispatchIS_Reports/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

Read the newest PUBLIC_DISPATCHIS ZIP on the single directory page.
Match the serial, CSV member name, record count and interval ending
time. Require exactly one non-intervention run. Warn for intervals ending
over ten minutes ago. Reject intervals more than five minutes ahead of
the clock. For isolated bad records, `skipped` counts the rows named in
`skipped_rows` and `missing` lists unavailable known links. A selection
without a verified flow fails. A new link requires review.

Use INTERCONNECTORRES fields METEREDMWFLOW, MWFLOW and MWLOSSES.
See [AEMO's model terminology](https://www.aemo.com.au/-/media/files/market-it-systems/der-guides/emms/emms-technical-specification-data-model-v53-april-2024-markedup.pdf#page=98).
Positive directions follow [constraint implementation guidelines, Table 1](https://aemo.com.au/-/media/files/stakeholder_consultation/consultations/nem-consultations/2023/constraints-implementation-guidelines/final-constraint-implementation-guidelines-v3.pdf#page=10)
and [AEMO's EnergyConnect registration](https://www.aemo.com.au/-/media/files/initiatives/project-energyconnect/meeting-documents/2026/aemo-transgrid--electranet-pec-market-integration-information-session-13426.pdf#page=13)
for NSW1-SA1. The link IDs come from the report. Names are lookup aliases.
Only the direction label changes with sign. No loss adjustment is applied.
EXPORTLIMIT and IMPORTLIMIT are the signed energy limits used on the
[AEMO dashboard](https://www.aemo.com.au/energy-systems/electricity/national-electricity-market-nem/data-nem/data-dashboard-nem).
Blank or invalid limits are null. If the table omits both limit columns,
the reader still returns verified flows with null limits. A header with
only one limit column fails validation. No remaining capacity is calculated.

JSON uses `scripts/provenance.py`. The offline `scripts/test_contract.py`
uses a shortened directory and a CSV with unrelated tables removed and
the footer recounted. `scripts/smoke_test.py` checks a live dispatch ZIP.
