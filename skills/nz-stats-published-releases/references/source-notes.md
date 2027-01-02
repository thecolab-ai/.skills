# Source notes

- Owner: Stats NZ. Licence: CC BY 4.0 unless otherwise stated, https://www.stats.govt.nz/about-us/copyright/
- Primary source: https://www.stats.govt.nz/news/
- Authentication: none
- Host: www.stats.govt.nz. No key. robots.txt sets `Crawl-delay: 10` and disallows `/admin` and `/Security`
- Last verified: 2026-12-30, newest story 22 December 2026, newest release 18 December 2026

## Lists

`/news/` and `/information-releases/` are the same list with different default filters. The skill calls `/news/` with explicit filters:

| Parameter | Meaning |
|---|---|
| `categoryFiltersID` | Content type: 138 news, 139 information releases, 493 experimental, 1625 indicators, 385 reports. Commas mean "or" |
| `topicFiltersID` | Topic. Names and numbers are read from `FilterTerms["128"]` on the page. Commas mean "or" |
| `start` | Offset, in steps of 12 |

Entries are in `PaginatedBlockPages` (`Title`, `PageLink`, `PageDate`, `MetaDescription`, `FeaturedText`), and paging in `Pagination`.

- A topic without a content type returns every type, so a content type is always sent
- `totalPages` never goes above 100. `start=1200` returns a page with no entries and no `Pagination`
- `PageDate` has no zone. It is New Zealand local time
- `FeaturedText` is used when `MetaDescription` is blank

## Pages

Text is in `PageBlocks` of class `TextBlock`, downloads in `DocumentBlock`, charts in `GraphTableBlock`. Contact and ISSN blocks are left out. Some older pages have another layout, and `read` then reports a changed format instead of an empty text.

`scripts/statsnz.py` and `scripts/polite.py` are shared with other Stats NZ skills. Keep the copies identical. Fixtures are trimmed copies of real pages, without staff names or contacts.
