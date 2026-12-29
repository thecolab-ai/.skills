# Source notes

- Primary owner: Fixture Download
- Primary source: https://fixturedownload.com/sport/football
- Data licence: Fixture Download personal non-commercial extracts
- Declared outbound hosts: fixturedownload.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

Use the read-only JSON feed linked from the season's View JSON page and
the default UTC preview. Compare teams, minutes, location, and goals. Retain the
preview stage and flag conflicting numeric rounds. Skip other mismatches and flag
counts that disagree. When both sources agree on the score but the feed
lists a conflicting winner, keep both fields and flag the conflict in
`issues`. A duplicate JSON key invalidates its fixture. The latest kickoff with a score across the verified
season supplies latest_data when available. It cannot date the feed itself.
Historical fixtures can be incomplete. No fixed refresh schedule assumed.

[Robots](https://fixturedownload.com/robots.txt) disallows /download/ and
some named crawlers and signals reference use only. Check that your use is
allowed. This reads /results/ and /feed/json/ without caching. Fixtures
use trimmed field layouts with synthetic values under the
[site terms](https://fixturedownload.com/terms).

Exit 2 for invalid filters, unavailable season or no match in a populated season, 3 for missing
time zones, 4 for blocks, 5 for outages and 6 for unverifiable data.
