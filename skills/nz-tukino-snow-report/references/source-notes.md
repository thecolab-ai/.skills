# Source notes

- Primary owner: Tukino Mountain Clubs Association
- Primary source: https://tukino.frenchsta.gg/
- Report page, linked but not fetched: https://www.tukino.org/snow-report on www.tukino.org
- Data licence: none stated
- Declared outbound hosts: tukino.frenchsta.gg
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

The report page is empty in its HTML. It loads a small script, [Ski-XML](https://github.com/naggyman/Ski-XML), written for the club, which reads the XML above. That is how the host is known to be the club's own feed.

## What the page's script does

- Joins `report/date` and `report/time` and adds a fixed `+12:00`, even in daylight saving time. That is an hour out in summer: the report printed 08:25 on 20 October 2026 was saved at 19:25 UTC, which is 08:25 daylight time. The skill returns the time as printed.
- Prints `status/label`, `road/brief`, `road/detail`, `snow/*`, `weather/*`, `information` and every `facility` label as they stand.
- Codes are for icons only: 2 open, 1 on hold, anything else closed. "Closed For Season" has code 4. The skill reads labels, not codes.

## Limits

- A `SingleField` report named Tukino is required.
- Facility IDs repeat between groups, so the group name is kept.
- The page describes the report as daily in the season. The cache header is five minutes.
- robots.txt on the feed host returns the same XML. The club's robots file allows the report page.
- The access road text holds the club's email and phone number. Each address or number is replaced with a marker and its sentence is counted in `left_out`.

## Errors

2 unknown option. 4 blocked. 5 unavailable. 6 not a Tukino report, or no valid date or field label. A missing time is only noted.

`tests/fixtures/report.xml` is the report of 20 October 2026 with the club's contact details replaced by made-up ones.
