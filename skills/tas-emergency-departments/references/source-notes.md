# Source notes

- Primary owner: Tasmanian Department of Health
- Primary source: https://www.health.tas.gov.au/patients/going-hospital/emergency-departments/emergency-department-waiting-times-tasmanias-public-hospitals
- Declared outbound hosts: www.health.tas.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Read the single hospital page linked from the department's dashboard. Check the hospital name, non-critical scope, units, activity class against the one active indicator and Unix extract time against the printed Hobart minute. Retain the source band as text. No cache. The 30-minute cutoff is a client safeguard, separate from the two-hour reporting window and any publisher refresh cadence.

Exit 2 indicates unknown hospital or bad arguments, 3 missing time zone data, 4 blocked, blank or rate-limited responses, 5 network failure and 6 changed, stale or future displays. Inspect `error.message` and any `retry_after`.

The [government copyright notice](https://www.tas.gov.au/codi) limits reproduction to attributed non-commercial use unless separately authorised. The fixture uses synthetic wait and activity values in trimmed markup.
