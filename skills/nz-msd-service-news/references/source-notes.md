# Source notes

- Primary owner: Ministry of Social Development
- Primary source: https://www.workandincome.govt.nz/about-work-and-income/news
- Data licence: CC BY 4.0, credit the Ministry of Social Development (https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html and https://www.studylink.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html)
- Declared outbound hosts: www.workandincome.govt.nz,www.studylink.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

Public HTML pages, no key. The robots file of [Work and Income](https://www.workandincome.govt.nz/robots.txt) has no exclusions for general agents. That of
[StudyLink](https://www.studylink.govt.nz/robots.txt) excludes `/search/` and `/tools-and-calculators/`, which are not used. Checked 2026-12-30.

| Page | Holds |
|---|---|
| [Work and Income news](https://www.workandincome.govt.nz/about-work-and-income/news) | This year's notices, ten to a page (`?start=10`), then `/news/2025` for the year before |
| [StudyLink news](https://www.studylink.govt.nz/about-studylink/news/index.html) | The few current notices, with summaries |
| [StudyLink 2026 archive](https://www.studylink.govt.nz/about-studylink/news/index-2026.html) | Every notice of a year, oldest first, title and date only |

## Shape and traps

- Work and Income uses `li.news-articles__article` cards with a `.dateformat` date. An article's first `<time>` is its
  publication date and "Updated on" its last edit.
- StudyLink uses `div.listing` with `.title a` and `.date`. The top item has a "Top story" label inside its link, in
  `#top-story`, which is not part of the title. An article's `.date` is its publication date, and the last edit is in the
  `DC.Date.modified` meta tag.
- The current StudyLink notices are also in the archive. They are merged, keeping the summary.
- StudyLink lists "Changes to payments from 1 April 2026" twice. The second address redirects to the first. It is reported
  once, with the other address in `also_listed_at`.
- Yearly archive pages are found from the links on the news page, not guessed.
