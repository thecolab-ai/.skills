# Source notes

- Primary owner: 95bFM
- Primary source: https://95bfm.com/shows
- Data licence: No open licence found. Reference use only.
- Declared outbound hosts: 95bfm.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

The station publishes a desktop grid and a mobile list in one HTML
response. Both contain recurring slots. No update interval or revision
date was visible. The reader ignores the on-air banner, sponsors and
descriptions. Only links on the station's own show paths are returned.

Grid weekday classes and column spans identify start days. List headings
and start seconds cross-check printed hours. The two views are joined
by weekday and start time. An overnight slot appears once on its start
day. Neither view is treated as authoritative when they disagree.
A missing slot in both views cannot be detected.

The fixture trims the two Wednesday Graveyard entries to time and show
link markup. Tests supply a synthetic week around them. Invalid input or
no matching start with no skipped entries exit 2. Blocked or rate-limited
requests exit 4, network errors 5 and an unverifiable week or a miss with
skipped entries 6. Respect any retry_after value.

Allow at least 10 seconds between 95bFM requests per robots.txt, which excludes /search/ and named crawlers including GPTBot and permits reference use but no AI training.
