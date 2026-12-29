# Source notes

- Primary owner: Clean Energy Regulator
- Primary source: https://cer.gov.au/markets/reports-and-data/nger-reporting-data-and-registers
- Data licence: Clean Energy Regulator, CC BY 4.0 unless otherwise stated. https://cer.gov.au/about-us/our-policies/copyright
- Declared outbound hosts: cer.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the newest financial year link at the index. CER publishes by 28 February
following the June year end. Check this deadline by Canberra calendar date
(Australia/Sydney) and flag stale releases from 1 March. latest_data is the
facility section's "Information as at" date. The extract can be republished.

Read the full embedded raw-data JSON in the annual HTML before display paging.
table_rows includes corporate totals (C), which are excluded from results.
total counts readable facility rows (F) before filters. returned counts
matching rows. There is no independent row count. Never add corporate and
facility rows or sum across reporting entities. A blank cell is unpublished.
Malformed values become unknown. Unidentifiable records and potential
matches with unavailable filter fields appear in `skipped_rows`. `generation_gj`
is the source GJ column. `grid_connected` describes connection to a designated
network. Off can include a connection to another network. If the GJ or
connection column is absent, its values are unknown and results are partial.

The fixture extracts ten rows from [CER's 2024–25 publication](https://cer.gov.au/markets/reports-and-data/nger-reporting-data-and-registers/electricity-sector-emissions-and-generation-data-2024-25).
State, fuel and grid labels reflect CER's classification based on public
sources including the Australian Energy Market Operator.

CER robots.txt excludes search URLs. These lookups read published data directly.
