# Source notes

- Owner: Ministry of Social Development, Guide to Social Development Policy (MAP).
- Front page: https://map.workandincome.govt.nz/map/index.html
- Archive list: https://map.workandincome.govt.nz/map/changes/map-changes.html
- One page a year: https://map.workandincome.govt.nz/map/changes/map-changes-in-2026.html, back to 1999
- Authentication: none. Plain GET, server-rendered HTML.
- Licence: CC BY 4.0 with stated exclusions such as logos and third-party material.
- Robots: map.workandincome.govt.nz/robots.txt redirects to the Work and Income file, which
  sets no limits for general agents.
- Updates: irregular, often several a month.
- Last verified: 2026-12-30. All 28 year pages were fetched and parsed. Every date heading was
  readable and fell in the page's own year.

## Layout

- The front page marks dates with `p.home-date` and topics with `p.map-homechangetopictop` and
  `p.map-homechangetopic`. It held four dates in December 2026.
- Year pages use `h2` dates and `h3` topics. A few `h4` headings are parts of the topic above.
  From 1999 to 2006 the text sits straight under the date, with no topic.
- Changes move from the front page to the year page after some weeks, so both are read and
  repeats are dropped by date, topic and text. In December 2026 the year page began at 30 November.
- In January the new year may have no archive page yet. The front page alone then covers it.
- Pop-up glossary text sits outside `#content` and is not read.

`scripts/mapguide.py` reads pages, `scripts/kit.py` handles errors and output and
`scripts/offline.py` serves saved pages to the tests. Fixtures are trimmed copies of real pages.
