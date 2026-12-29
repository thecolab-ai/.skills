# Source notes

- Primary owner: The Community Grocer
- Primary source: https://www.thecommunitygrocer.com.au/markets
- Data licence: No open licence identified. Commercial reuse rights unknown.
- Declared outbound hosts: www.thecommunitygrocer.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET of the public HTML. Read the announcement, regular operating statement and weekly cards. Check card count and titles against embedded data when present. Exclude testimonials and signup controls. The [robots file](https://www.thecommunitygrocer.com.au/robots.txt) restricts API and formatted data paths.

Verified seven cards. Regular hours applied weekly, with an undated holiday break in the announcement. There is no independent total or update date. Each card contains its suburb, the weekly time range, access directions and an acknowledgement. The fixture keeps the announcement and one trimmed example.

An unfiltered empty list returns the announcement and an unknown schedule. A missing list or conflicting card counts exit 6. A conflicting title skips that card. A filter miss on a complete nonempty list exits 2. A miss with skipped cards or an unknown schedule exits 6.
