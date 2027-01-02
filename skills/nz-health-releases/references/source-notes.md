# Source notes

- Primary owner: Ministry of Health
- Primary source: https://www.health.govt.nz/information-releases
- Data licence: CC BY 4.0 unless otherwise specified
- Declared outbound hosts: www.health.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Addresses read

| Command | Address |
|---|---|
| `recent` | `/feeds/media-atom.xml`, `/feeds/publications-atom.xml`, `/information-releases` |
| `search`, `registers` | `/sitemap.xml` (about 870 KB, 2,500 news, publication and release pages) |
| `show` | one `/news/`, `/publications/` or `/information-releases/` page |
| `advice` | the sitemap, then one page per minister for the month (up to about four) |

robots.txt excludes `/search/`, `/news?`, `/publications?` and `/information-releases?`. The skill never sends
a query string to the site, so it cannot page through the listing or use the site's own keyword search.

## Traps

- Both feeds are RSS 2.0 despite their names. `pubDate` can be weeks before the publication date shown in the
  item, so the date in the item text is used and `pubDate` is kept as `feed_date`.
- The Ministry's yearly index of advice pages can lag behind the pages themselves, so months come from the sitemap.
- Advice pages have carried a table (`Date Sent`, `Reference`, `Title`) since the January 2026 month, though not
  always: July 2026 for the Minister of Health had none on 30 December 2026. Earlier months have PDFs only.
- A document is tied to a table row by its reference number. Documents that match no row are in
  `meta.registers[].other_documents`.

On 30 December 2026 the reader was run over 28 advice pages and 25 other pages with no unreadable rows.
Fixtures are trimmed real pages and feeds, CC BY 4.0, holding only published titles and dates.
