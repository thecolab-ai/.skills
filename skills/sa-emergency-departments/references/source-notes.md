# Source notes

- Primary owner: SA Health
- Primary source: https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/EDDashboard.html
- Data licence: CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.sahealth.sa.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

SA Health's ED dashboard reads json/ED001.json and json/ED_Message_Board.json
relative to the dashboard. It omits the final empty hospital. The roster
covers FMC, LMH, MH, NHS, RAH, TQEH and WCH. The source tooltips define WTBS,
COM_TREAT, CAP and AVG_WAIT. The latter is displayed with zero decimal places.
Retain the decimal feed value. Stop for dashboard notices or a changed roster.
When all seven codes share one timestamp, skip conflicting duplicates
and invalid individual rows. Empty average waits remain unknown.

The dashboard FAQ describes 30-minute updates. Both ED001 and the
dashboard clock ED_Etl_Cntrl still showed 23:30 on 23 December after
01:30 Adelaide time the following day. Use the observation time even
when the file has been republished. As local safeguards, flag snapshots
over 60 minutes old as stale historical readings and reject them after
six hours. These limits are not SA Health service guarantees.
Interpret DTM in Australia/Adelaide and reject ambiguous or
nonexistent wall times. On 23 December 2026 the 21:00 DTM matched
ED_Etl_Cntrl.json and the Flinders and Royal Adelaide rows matched the
dashboard feed. Fixture credit © Government of South Australia, SA Health,
trimmed dashboard JSON. See SKILL.md for licence and exclusions.
