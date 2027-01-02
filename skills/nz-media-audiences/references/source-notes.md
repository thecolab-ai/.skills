# Source notes

- Primary owner: NZ On Air. Surveys were carried out by Verian, Glasshouse Consulting and Colmar Brunton.
- Primary source: https://www.nzonair.govt.nz/news/?type=research
- Terms: https://www.nzonair.govt.nz/copyright-and-terms-use/ allows free reproduction that is accurate, not misleading, and acknowledges source and copyright. The 2026 article adds that its infographic is free to use with credit.
- Robots: https://www.nzonair.govt.nz/robots.txt allows everything except `/admin/` and `/django-admin/`
- Declared outbound hosts: www.nzonair.govt.nz
- Authentication: none
- Last verified: 2026-12-30, 15 editions from 2014 to 2026, every article read

## How the pages work

- The research listing has 10 pages of 12 items. An item counts as an audience survey when its title has "Where Are The ... Audiences" or "Media Use".
- The listing's `datetime` attribute is 2018-05-05 on every card. Dates come from the displayed text and from the article.
- The listing item "Audience data" holds Nielsen ratings, which the page says may not be republished. It is never fetched.
- Findings are the paragraphs and bullets inside `div.rich-text`. Headings can sit outside those blocks, so they are followed in page order.
- The infographics and reports are PDFs. Text pulled from the infographic comes out in the wrong order, so only links are returned.
- `survey_method` picks out passages that state a sample, ages or margin of error. The Māori, youth, and Chinese and Indian articles do not state one, so it can be empty.
- New general surveys have come out every one or two years.

`scripts/provenance.py` builds the JSON envelope, `scripts/webpage.py` reads pages and maps failures to exit codes, and `scripts/testkit.py` supplies canned replies to the tests.
