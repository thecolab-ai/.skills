# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/Dispatch_SCADA/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

Read the newest PUBLIC_DISPATCHSCADA timestamp and serial from the directory.
Check the single ZIP member, CSV headers, serial, interval and report counts.
[DISPATCH_UNIT_SCADA](https://tech-specs.docs.public.aemo.com.au/Content/TSP_EMMSDM54_Oct2024/EMMS_DMv5.4_Nov24.pdf#page=64)
covers scheduled, semi-scheduled and some non-scheduled units. SCADAVALUE
is instantaneous at the start (`meta.latest_data`). SETTLEMENTDATE is the
interval end. Warn after ten minutes and reject ends over five minutes ahead.

Match DUID to station, region and CO2E_ENERGY_SOURCE in the weekly
[CO2EII generator file](https://nemweb.com.au/Reports/Current/CDEII/CO2EII_AVAILABLE_GENERATORS.CSV).
Reject future lists and warn after nine days. Identical matches across
generator sets collapse to one. Sum each DUID once, preserving the file's
energy source labels. Multiple distinct matches count as ambiguous.
The generator file can lag fleet changes. A reported zero is distinct from
an absent DUID or missing reading.

`paging_complete` confirms both downloads were read in full. Coverage
remains partial. `scada_units` and `matched_units` refer to usable readings
across the entire report. `returned` counts output rows. For isolated bad
records `meta.skipped_count` and `meta.skipped` identify the exclusions.
A DUID with a damaged mapping and a remaining candidate stays ambiguous.
Case or surrounding whitespace can identify a damaged DUID for this
warning only. If the damaged row cannot be tied to a DUID, the lookup
fails because it could change the fuel classification of any unit.

Station matching ignores accents, case, quotes and dash styles. It returns
one signed reading per matching DUID with all distinct candidates.
`meta.station_duids_without_readings` lists matching weekly IDs without
usable readings. A lookup with no usable reading fails.

Use `scripts/test_contract.py` offline and `scripts/smoke_test.py`
for a live check. JSON uses `scripts/provenance.py`.
