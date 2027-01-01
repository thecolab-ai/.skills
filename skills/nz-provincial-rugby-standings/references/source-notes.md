# Reading the NPC table

- Authentication: none
- Last verified: 2026-12-23

The [competition URL](https://www.rugbyfixturestoday.com/competitions/bunnings-npc)
redirects to the publisher's selected season. Only the National Provincial
Championship table and its own update date are read. The separate fixtures
can include playoffs. During verification, team positions, games played and
points agreed with [NZ Rugby's regular season table](https://www.provincial.rugby/npc/fixtures-and-results)
for Canterbury, Northland and Auckland.

Incomplete positions, unequal wins and losses or a nonzero sum of points
differences flag a partial answer. These checks cannot detect a balanced
omission at source. An absent team in a partial table is unresolved (exit 6).
Blocked requests exit 4, network failures 5, and malformed tables 6.
