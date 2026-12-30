# Source notes

- Primary owner: Ocean Swims NZ
- Primary source: https://oceanswims.nz/
- Data licence: No reuse licence identified
- Declared outbound hosts: oceanswims.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [calendar](https://oceanswims.nz/) links a JSON alternate and an
iCalendar download. Read the default API season, pin it for subsequent
offsets and require consistent counts and cache timestamps. Warn on the
stale flag or cache ages above 24 hours. Reject future times over five minutes
and incomplete pages. No refresh interval or explicit licence found.

Retain the distance text. A null metres list can accompany malformed
or absent text. An empty slug can point to the whole season. Determine
past calendar dates in Auckland, independently of server time.
Backup labels come from the event name. Follow no organiser links.
Fixtures trim public event facts into two small pages with adjusted counts. The empty response came from /api/events?from=2027-12-01 on 26 December 2026.
