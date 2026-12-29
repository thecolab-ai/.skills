# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/GBB/GasBBActualFlowStorageLast31.CSV
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

Read the single CSV, with no paging. The fixture retains production, power, large user and export plant rows on 21 and 22 December 2026 from AEMO Actual Flow And Storage Last 31. See the [AEMO report guide, section 4.1](https://www.aemo.com.au/-/media/files/stakeholder_consultation/consultations/gas_consultations/2024/amendments-to-gbb-procedures-for-renewable-gas/decision/guide-to-gas-bulletin-board-reports-v23.pdf) for units, participant revisions and gas day definitions.

Read Supply for PROD and Demand for BBGPG, BBLARGE and LNGEXPORT. Exclude PIPE, COMPRESSOR and STOR rows to avoid mixing pipeline transfers and stored stocks with facility quantities. Preserve reported precision. The file can have fewer than 31 days. Warn if yesterday is missing by 14:00 AEST, allowing one extra day earlier in the day. The latest day can be provisional. Without an explicit date, select the newest day reporting at least one matching quantity. Never mix dates. Allow five minutes of submission clock skew.

Location and location_id come from the board's LocationName and LocationId. Several facilities can share a location. Check the location on each reading before choosing the gas day. A different location on another day does not invalidate the facility. Conflicting locations on the same facility and day make that reading unknown.

The group total counts distinct facilities in the rolling file. Matched counts those in scope after state and name filters. Returned counts those with data on the selected day. A missing facility can also reflect a registration change. With no usable selected values the lookup fails. Conflicting duplicate quantities are unknown for that facility and day. Check partial, skipped and missing_or_incomplete even when paging_complete is true.

A complete CSV header followed by a line ending and no records returns an empty list. Coverage and measurements remain unknown. Malformed files fail validation.
