# Source notes

- Owner: Ministry of Social Development (MSD).
- Authentication: none
- Last verified: 2026-12-30
- Statistics home: https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/index.html (not read)
- Only host contacted: `www.msd.govt.nz`. robots.txt excludes `/search/` and `/s/`, not these pages.

| Series | Page |
|---|---|
| Monthly Benefits Update | https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/monthly-reporting/ |
| Monthly Housing Update | https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/housing/monthly-housing-reporting.html |
| Benefit Fact Sheets | https://www.msd.govt.nz/about-msd-and-our-work/publications-resources/statistics/benefit/index.html |

## Layout

- The table is the first one after the heading "Release timetable", with two columns: the reporting
  month or quarter end, and "Published".
- The monthly benefits header row uses ordinary cells, not header cells.
- Housing dates carry a weekday ("Friday, 22 January 2027"). A weekday that does not fit its date brings a warning.
- `out_now` is the newest period named in the page's own data file links.
- `page_changed` is the page's `DC.Date.modified`.

## Failures

- One page that cannot be read does not hide the other two: the answer is marked `partial`.
- If the page you asked for with `--series` cannot be read, the command fails.
