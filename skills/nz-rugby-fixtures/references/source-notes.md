# Fixture Download season JSON

- Authentication: none
- Last verified: 2026-12-23

Each competition's “View JSON” page links to a full feed under
https://fixturedownload.com/feed/json/ with a competition slug and year.
Only that single JSON array is requested. The source gives match timestamps
in UTC. The retrieval timestamp is independent of the dates in the draw.

Require consecutive match numbers and at least the number listed on the
verification date. The 2027 Super Rugby finals used midnight UTC, TBC venues
and unannounced teams. Treat any of those indicators as provisional. Do not
convert a placeholder to an apparent NZ kick-off. The fixture uses the
trimmed source schema with invented games and scores because reuse is limited.

Unknown teams, rounds, seasons and empty intersections give exit 2. A blocked
or rate-limited request gives 4, a network failure 5, and an inconsistent
season, missing fields, short file or invalid score pair 6.
