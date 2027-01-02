# Source notes

- Notices: https://www.customs.govt.nz/about-us/news/important-notices
- Notices archive: https://www.customs.govt.nz/about-us/news/important-notices-archive with one
  page a year, 2016 to 2025 on 30 December 2026
- Media releases: https://www.customs.govt.nz/about-us/news/media-releases
- An archive page is a plain list of links with a title and summary and no dates. The 2025
  page held 22 and matched the sitemap.
- The two current pages name their list in `data-parent-id` and loads it from
  `/api/news/items?parentId=<id>&pageNumber=1&pageSize=100&sortAscending=true&sortBy=Recent`.
  The id is read from the page on every run. Pages count from 1 and 100 a page is accepted.
  `sortAscending=true` with `Recent` is newest first.
- Reply: `totalResults`, `pageNumber`, `pageSize` and `results` with `id`, `title`,
  `description`, `publishDate` ("17 Dec 2026"), `url`.
- Checked 30 December 2026: 16 notices in 2026, 369 media releases, 113 of them dated
  5 February 2020 (loaded together that day, some about events in 2017 to 2019).
- The whole list is read (up to four requests) and compared with `totalResults`. Fewer items
  than that gives `meta.partial` and a note.
- An item with no title or link is left out, counted and named. One with no readable date is
  kept with a null date, but cannot match `--since` or `--until`.
- The current notices page can be truly empty in early January, when Customs starts a new
  year. That is a successful empty answer with a note about the archive.
- `read` takes only addresses under the three paths above. It gives all the text of the main
  column, collapsible parts included (one 2025 notice keeps 21 of them), with tables and links.
- robots.txt (30 December 2026) leaves `/about-us/` and `/api/` open to general agents.

## Declarations

- Primary owner: New Zealand Customs Service
- Primary source: https://www.customs.govt.nz/about-us/news/important-notices
- Data licence: CC BY 4.0
- Declared outbound hosts: www.customs.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30
