# Source notes

- Owner: Summerfruit New Zealand, the industry body.
- Authentication: none
- Last verified: 2026-12-30
- Current page: https://www.summerfruitnz.co.nz/industry/market-data (HTML, no login or script needed).
- Earlier seasons: linked from the current page's side menu. The address ending (`market-data-8`) is an
  arbitrary CMS number, so it is always read from the link, never built.
- Only host contacted: `www.summerfruitnz.co.nz`. One request, or two for an earlier season.

## Layout

- Heading `Export sales 2026-27 (kgs)` gives the season and the unit. Another unit is refused (exit 6).
- `Data collected as at 27/12/26` dates the destination table and `week ending 27/12/26` the weekly
  table. Both are day/month/year.
- Destination table: blank top-left cell, five fruit columns, one row per destination, then `Total`.
- Weekly table: `Loaded this week`, `Loaded YTD`, previous season YTD and `YTD change`.

## Traps

- On the 2025-26 page the peach rows add to 77,949 kg but the published total is 80,289 kg. The CLI
  returns the published figures with a warning.
- One unreadable figure becomes `null` with a warning and `partial`. The rest is still returned.
- Outside the season the page keeps its last figures, so an old date brings a warning.
