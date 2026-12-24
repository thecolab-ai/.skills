# Ambulance dashboard inpatient panel

Authentication: none
Last verified: 2026-12-23

The [SA Health dashboard](https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/MHSDashboard_rwd.html)
uses [MHS003](https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/json/MHS003.json)
for this table. Its timestamp DTM1 drives CurrentDateIP, separately from
the emergency and specialty panels. Require six metro codes at one time
and the known final blank record, which the dashboard filters out.
Check the [dashboard alerts](https://www.sahealth.sa.gov.au/wps/themes/html/Portal/js/OBI_DATA/json/MHS_Message_Board_Alert.json)
and stop on anything other than an empty array. Never treat missing values
as zero. The 90-minute warning threshold is a local
precaution. The source gives no guaranteed update interval. During
overnight checks the midnight reading remained available nearly two
hours later. Use the panel timestamp for age, even if the server updated
the file more recently. RAH counts changed while the panel still showed
midnight. Individual reading times are unknown. Older snapshots are historical.

Exit 2 covers unsupported codes, 3 missing time zone data, 4 blocked or
rate-limited requests, 5 network failures and 6 unverifiable counts or dates.
The fixture is a trimmed extract of MHS003, © Government of South Australia,
SA Health, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
