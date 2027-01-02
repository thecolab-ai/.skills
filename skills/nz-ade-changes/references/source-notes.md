# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/large-datasets/aotearoa-data-explorer-changes-by-date/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Last verified: 2026-12-30. 14 notices, from 10 October 2025 to 25 November 2026
- Update frequency: irregular

Text is HTML in `PageBlocks[].Content` of the page's embedded JSON:

- `<h2>` holds a month and an anchor such as `#Nov26`. Each notice's `url` uses that anchor
- `<h3>` starts a notice as `25 November 2026: Title`. A title can hold more colons, and one day can have several notices
- `<p>` and `<ul>` follow until the next heading. A list belongs to the paragraph above it
- Table codes such as `JUS_FIS_001` or `CEN23_MAO_071` are in some list items. Links to a table are kept in `items[].url`
- An `<h3>` with no readable date is skipped, counted and named

The ADE API at `api.data.stats.govt.nz` needs a subscription key and is not used. `scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical.

Fixture: the page text with long lists shortened.
