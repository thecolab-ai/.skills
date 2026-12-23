# Source notes

- Primary owner: NSW Rural Fire Service
- Primary source: https://www.rfs.nsw.gov.au/feeds/majorIncidentsCAP.xml
- Data licence: CC BY 3.0 Australia
- Declared outbound hosts: www.rfs.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The RFS feeds page links the EDXL distribution with embedded CAP 1.2 alerts.
It describes 30 minute incident updates. The CLI rejects reports older than
60 minutes or over two minutes ahead, empty distributions, expired messages,
unexpected paging and malformed or duplicate incidents. Each object must
have a single public, actual alert or update and one zero-radius location.
A report can omit real incidents. The feed provides no independent count.

`meta.latest_data` is the distribution's dateTimeSent. `updated_at` is CAP
sent, which can be much older. `message_expires` applies to the message only.
Retrieval is UTC. The RFS AlertLevel and IncidentType parameters preserve
the website's terminology, which can differ from CAP event and severity.

JSON uses `meta` and `results`. GeoJSON uses `meta` and `features`. Failures
use the JSON error envelope in machine modes. Exit 2 means invalid input
or an unlisted council, 4 blocked or throttled, 5 unavailable and 6 invalid
or stale report. Incident state is unknown on failure.

The test fixture is a trimmed two-entry NSW RFS distribution with unused
fields removed. See SKILL.md for the credit and reuse terms.
