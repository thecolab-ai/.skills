# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/ROOFTOP_PV/ACTUAL/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-23

Read the single NEMWeb directory, then one ZIP. Only MEASUREMENT files
are eligible. Match the requested interval plus 30 minutes to a filename,
or choose the newest, taking the highest serial for a tie. Confirm the
serial, all five interval ends and regions and the footer count in the CSV.
Reject missing values, changed links, paging and future intervals.
Default lookups reject interval ends over 70 minutes old, allowing for
publication lag and the half-hour cadence. Explicit historical lookups
require an exact match in the current listing.

The [AEMO MMS data model](https://visualisations.aemo.com.au/aemo/nemweb/MMSDataModelReport/Electricity/MMS%20Data%20Model%20Report_files/MMS_111.htm)
defines POWER as estimated MW and QI as the estimate's quality indicator.
Keep QI as supplied. The JSON metadata from scripts/provenance.py contains
the specific ZIP URL, region counts before and after filtering, and separate
observation and retrieval times. Blocked requests or missing data are errors.
