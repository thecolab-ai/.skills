# Source notes

- Primary owner: Adelaide Oval SMA Ltd
- Primary source: https://www.adelaideoval.com.au/whats-on/
- Data licence: No open licence identified. See the venue terms in SKILL.md.
- Declared outbound hosts: www.adelaideoval.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The venue supplies all event cards in the initial HTML, including those
behind View all Events. Require the number of cards to match event-count.
A zero counter with an empty list and no event markers returns an empty
snapshot with a caution. A missing counter or conflicting content fails.
Use data-event-date for the year and month, then check the weekday, date
badge and published start label. On a multi-day card the end badge appears
before the start. Treat a lower end month as a year rollover and reject
unverified spans longer than 31 days. The fixture trims factual listing
fields and removes images and buttons. Read the venue’s category list from
`data-event-types` on each card. Report malformed or duplicate cards by
position and title. A redirect or a count mismatch invalidates the calendar.

Exit 2 indicates bad input or no match, 3 missing time zone data, 4 blocked
or rate limited, 5 unavailable and 6 changed, stale or incomplete data.
