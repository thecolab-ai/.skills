# Source notes

- Owner: Ministry of Social Development. MAP is the Guide to Social Development Policy.
- Contents: https://map.workandincome.govt.nz/map/income-support/extra-help/disability-allowance/index.html
- Authentication: none. Plain GET, server-rendered HTML.
- Licence: CC BY 4.0 with stated exclusions such as logos and third-party material.
- Robots: map.workandincome.govt.nz/robots.txt redirects to the Work and Income file, which
  sets no limits for general agents.
- Last verified: 2026-12-30. All 61 pages that `topics` then listed were fetched and parsed, and every
  word in each page's content area was accounted for in the output.

## Layout

- `#content` holds one `h1`, then `div.block` parts with `h2` headings, paragraphs, lists and
  tables. Navigation, the sidebar and pop-up definitions sit outside it or are skipped.
- The contents page is a nested list. The chapters used by `topics` are "Evidence required on
  application for Disability Allowance", "Costs paid for", "Types of costs" and "Costs not included".
- Merged table cells are repeated in each row and column they cover. Table header cells are
  ordinary cells, so the first row is usually, but not always, the header.
- `DC.Date.modified` is the page's last edit, including small edits. Pages are edited one at a time.
- Page addresses are read from the live contents list each time, so a moved page is followed.

`scripts/mapguide.py` reads the pages, `scripts/kit.py` handles errors and output and
`scripts/offline.py` serves saved pages to the tests. Fixtures are trimmed copies of the contents
page, "Proof of transport costs" and "Rental equipment".
