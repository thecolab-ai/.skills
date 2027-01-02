# Source notes

- Primary owner: Bettr Online Doctors, part of Tāmaki Health
- Primary source: https://www.bettr.co.nz/pricing/
- Declared outbound host: www.bettr.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Terms

[robots.txt](https://www.bettr.co.nz/robots.txt) allows every path. The
[telehealth terms](https://www.bettr.co.nz/telehealth-consent-privacy-terms-conditions/) cover consent and patient privacy
and hold no ban on automated access. The pages are marked "Copyright © Tāmaki Health 2026. All rights reserved."

## Requests

`prices` reads the [price page](https://www.bettr.co.nz/pricing/), the [sitemap](https://www.bettr.co.nz/sitemap.xml) for
its change date, and the [page about under 14s](https://www.bettr.co.nz/pricing/free-for-under-14s/) to compare. `hours`
reads the [opening hours](https://www.bettr.co.nz/online-doctors/opening-hours/) and the sitemap.

## Traps

- Cells for enrolled patients hold two prices: "(CSC)" and "(No CSC)". A cell with "FREE" alone is for both, so `card` is
  null.
- **Bettr contradicts itself.** On 2026-12-30 the page about under 14s, last changed in mid 2025, showed $30 for a casual
  child without a Community Services Card and higher prices for ages 14 to 17. The price page, changed on 2026-07-31,
  shows that child as free. The opening hours page also says that under 14s are free when "enrolled or have a CSC". The
  skill uses the price page and gives the other price beside it.
- The two pages also differ on who is excluded from the surcharge.
- The surcharge is a line of text under the table, not a column.
- If the page about under 14s is taken down (HTTP 404 or 410), there is nothing to compare and the answer is complete. If
  it cannot be read for another reason, the answer is marked partial.
- Sitemap times are UTC and are shown as New Zealand dates.
