# Source notes

- Primary owner: Dunedin City Council
- Primary source: https://www.dunedin.govt.nz/news-and-events/public-notices/notified-road-closures
- Data licence: Council copyright. Request permission and credit the source.
- Declared outbound hosts: www.dunedin.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public notice index plus at most one detail page. No pagination or
independent total observed. Count notices, including past events. No stated
update frequency. Warn on indexes over 90 days old and reject future dates.
latest_data is the council's index update date. Each notice has its own
update, potentially earlier or later. Times are local wall times without a
source offset. An end time without a date belongs to the same day. A missing end remains null.

Skip and identify incomplete cards, withdrawn entries, unreadable times
and both sides of duplicate links. Reject incomplete page structure and
indexes with no verifiable notices.
Details require the same title, time text and location. If detail parsing
fails, read the original link from the index. The trimmed examples use
substitute events. See SKILL.md for terms.

Dunedin City Council’s robots.txt excludes query strings and internal paths, which this lookup avoids.
