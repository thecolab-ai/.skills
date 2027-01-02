# Source notes

- Primary owner: Toitū Te Whenua Land Information New Zealand
- Primary source: https://www.linz.govt.nz/products-services/camping-areas/camping-areas-central-otago-and-south-canterbury
- Data licence: CC BY 4.0 unless otherwise specified, https://www.linz.govt.nz/copyright
- Declared outbound hosts: www.linz.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Page layout

- District headings are `h2` with "camping area" in them. Each site is an `h3` below one, followed by a link to its PDF notice and a list.
- The first list with a "Location", "Coordinates" or "Maximum stay" line is the site's list. Paragraphs and other lists under the site are added to `published`.
- "Camping area rules" is a separate `h2`. It repeats each site's limit, and the skill compares the two.
- The first sentence gives the number of sites. A different count marks the answer partial.
- The update date is the `time` element beside "Last updated".
- Coordinates are WGS84 latitude then longitude, kept at the published precision.

robots.txt excludes `/search/` and administration paths, not this page. The page changes when the rules do, with no fixed schedule.

## Errors

2 unknown site or option. 4 blocked, including an empty HTTP 202 reply. 5 unavailable. 6 changed layout. A filter that no site meets is a successful empty answer.

`tests/fixtures/camping.html` is the main part of the page of 17 November 2026.
