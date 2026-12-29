# Source notes

- Primary owner: Coopers Stadium
- Primary source: https://www.coopersstadium.com.au/events/
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: www.coopersstadium.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the single event grid on each request. Preserve a partial result for isolated broken or repeated cards. Reject unexplained card counts, pagination and truncation. Warn if all events have passed. There is no published refresh interval.

For a schedule, follow only a slug in that grid. Verify canonical URL, heading and the local start in the When section. The opening paragraphs in Event Details can establish match order independently of the title. Return them separately and stop before the entry conditions. Preserve the ordered lines and timing qualification. The article modification metadata gives latest_data for that page only. A 17 January 2027 entry called its last time a match start after the second half. Surface the inconsistency without changing the label.
