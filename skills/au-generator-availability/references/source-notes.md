# Source notes

- Primary owner: Australian Energy Market Operator (AEMO)
- Primary source: https://nemweb.com.au/Reports/Current/MTPASA_DUIDAvailability/
- Data licence: AEMO Material may be used for any purpose with accurate attribution to AEMO and the material.
- Declared outbound hosts: nemweb.com.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-26

Select the newest timestamp and serial from the unpaged directory.
Several runs are published most days. Warn after 42 hours to allow for the observed
Saturday to Monday gap. Allow five minutes of clock skew.
Check the issue time in the CSV control record (`latest_data`), separately
from PUBLISH_DATETIME (`run`) and each unit's LATEST_OFFER_DATETIME.

Scan one ZIP up to 7 MB with one matching CSV up to 80 MB. Check version 3,
serial, footer count, all five regions and a continuous horizon of at least
1,080 days starting within eight days of the run. `report_rows` counts all
unit-days. `total_units` counts distinct DUIDs in the file. For the selected
date and filter, return known rows, naming missing or duplicate units.
A unit absent throughout the report cannot be detected. Blank or invalid
quantities and dates are unknown. Carryover status is the source flag
(1 yes, 0 no). Unit state is the published code. `recall_days` preserves
PASARECALLTIME in [whole days](https://markets-portal-help.docs.public.aemo.com.au/Content/MTPASA/MTPASA_Bid_file.htm).
Blank is null. A malformed value also marks the offer partial.

See AEMO's [PASA outputs](https://www.aemo.com.au/energy-systems/electricity/national-electricity-market-nem/data-nem/market-management-system-mms-data/projected-assessment-of-system-adequacy-pasa)
and [MT PASA report fields](https://www.aemo.com.au/-/media/files/electricity/nem/planning_and_forecasting/pasa/mt-pasa-process-description-v62.pdf).
The fixture retains six rows for 27 December from AEMO's 23 December 2026
18:00 AEST run with a recounted footer. Tests extend the dates synthetically.

`invalid_count` and `invalid_rows` cover malformed records across the file.
`skipped` counts missing, conflicting or duplicate units for the selected
day and filter. The two counts can overlap. A verified zero-row file
has unknown coverage. Invalid headers, run, footer or horizon fail validation.
