# Source notes

- Owner: National Cyber Security Centre (NCSC), part of the Government Communications Security Bureau. CERT NZ is
  now part of it.
- Authentication: none
- Last verified: 2026-12-30
- List: https://www.ncsc.govt.nz/alerts/ and `?start=12`, `?start=24`, following the page's own links
- One alert: https://www.ncsc.govt.nz/alerts/<name>/
- Only host contacted: `www.ncsc.govt.nz`. robots.txt does not exist (404), nor does an RSS feed.
- Licence: CC BY 4.0, https://www.ncsc.govt.nz/legal-privacy-and-copyright/. Images, logos, design and other
  parties' material are excluded.

## Contents on 30 December 2026

106 alerts from 18 February 2022 to 21 December 2026, newest first, 12 to a page: 76 vulnerability alerts,
22 joint agency advisories and 8 scam alerts. All parsed.

## Requests

- `alerts` without a filter reads 1 or 2 pages. A search or a category reads up to 10, with a pause between
  them, and takes 10 to 25 seconds. `alert` reads one page.
- After about 50 quick requests the site answered HTTP 403 for a few seconds. That is exit 4. Wait, then retry.
  If it happens part way through a search, what was read is returned as `partial`.

## Traps

- The site links one empty page after the last alert. That is the end of the list, not a fault. An empty page
  with more pages after it is a fault.
- The page's hidden metadata has the word "Published" for a date. The visible card date is used.
- An alert that NCSC updates keeps its first date in the list and gets "UPDATED" or "update" in its title.
- An alert page showing 12:00AM had no time set. Only its date is returned. `published_as_shown` has the text.
- TLP (Traffic Light Protocol) says who may be told. "Clear" means anyone. All alerts checked were Clear.
