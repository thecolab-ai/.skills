# Source notes

- Primary owner: WA Department of Health
- Primary source: https://www.health.wa.gov.au/Reports-and-publications/Emergency-Department-activity/Data?report=ed_activity_now
- Data licence: Restricted, see copyright terms in SKILL.md
- Declared outbound hosts: www.health.wa.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The report is a single HTML table. The parser expects the ten metropolitan
departments in the verified layout. It checks column order, units, unique
names and the relationship between waiting and total patients. The fixture
keeps one row of table structure with synthetic hospital, time and counts.

The page shows a local timestamp without a zone label. The CLI uses AWST and
rejects snapshots older than 30 minutes or more than two minutes ahead of
the clock. These are local safeguards. The page gives no refresh guarantee.
