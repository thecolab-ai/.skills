# Source notes

- Primary owner: Fixture Download
- Primary source: https://fixturedownload.com/sport/netball
- Data licence: Personal non-commercial use only. See https://fixturedownload.com/terms
- Declared outbound hosts: fixturedownload.com
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Fetch one public HTML page at `/view/json/super-netball-YYYY` and decode the
escaped JSON array in its textarea. The site's robots.txt disallows
`/download/`. This skill uses only the view. Test records use invented data
in the observed schema. The site normally updates once a day and may revise
results or the format.

The index listed 2018 through 2026 at verification. The page has no pagination
or independent total. In JSON, `meta.latest_data` is the requested season
confirmed by the page title. `total` counts source rows before local filters.
`returned` counts matching records in `results`. A partial answer lists
unreadable rows by position and reason. Match numbers repeat in 2020 and 2021,
so conflicting pairings in the same round are isolated by team names instead.
The last listed round need not be the grand final. Team filters recognise
the long labels in 2018–19 and the shorter equivalents from 2020. A supplied
`Winner` must agree with the posted score. Duplicate JSON keys invalidate
only the affected fixture.

Exit 2 means invalid input or no match in a populated season, 3 missing time zone data, 4 blocked
or rate limited, 5 unavailable and 6 changed or unusable data, including
an inconclusive lookup after skipped rows. JSON failures include `error` and
an empty `results` list.

Robots.txt excludes /download/ and named crawlers including GPTBot and ClaudeBot, and signals reference use only with no AI training.
