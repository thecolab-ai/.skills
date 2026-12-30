# Source notes

- Primary owner: Hamilton City Council via Jonas Leisure
- Primary source: https://hamcc.jonasleisure.co.nz/ResourceAvailability
- Waterworld: https://hamcc.jonasleisure.co.nz/ResourceAvailability/5
- Gallagher Aquatic Centre: https://hamcc.jonasleisure.co.nz/ResourceAvailability/6
- Declared outbound hosts: hamcc.jonasleisure.co.nz
- Data licence: Personal informational non-commercial use with attribution under [council terms](https://hamilton.govt.nz/terms-of-use/). The portal also credits Jonas Leisure.
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

One GET returns the selected centre and a facilities component. Read its
HTML-escaped items and date-strings JSON. The public timetable labels
the counts as spaces left by pool and start time. Only an explicit zero
is returned as zero. Check all seven date headers before indexing a row.
The footer gives the source's local Data retrieved time without an offset.

The portal advertises real-time availability without a guaranteed refresh
interval. Warn on a different NZ day or data over 30 minutes old. Reject timestamps more than two minutes ahead. No caching.
The fixture uses the component structure with sample dates and counts.
