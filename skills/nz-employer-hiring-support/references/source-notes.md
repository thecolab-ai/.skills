# Source notes

- Primary owner: Work and Income, Ministry of Social Development
- Primary source: https://www.workandincome.govt.nz/employers/subsidies-training-and-other-help
- Data licence: CC BY 4.0, credit the Ministry of Social Development (https://www.workandincome.govt.nz/about-this-site/privacy-disclaimer-and-copyright-information.html)
- Declared outbound hosts: www.workandincome.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

Public HTML pages, no key. [robots.txt](https://www.workandincome.govt.nz/robots.txt) has no exclusions for general agents.
Checked 2026-12-30: seven programme pages, updated between 25 June and 24 July 2026.

## Shape and traps

- The directory page's menu links every programme page below its own address. The CLI finds programmes from those links, so a
  new one appears by itself. The directory's own cards show only four and send Flexi-wage to the job seeker page.
- Each page has one main heading, then sections under `h2` and `h3`. Menus above and "Related" and "Share" below are dropped.
- `amounts` takes the `h2` sections that say what is paid ("What you can get", "Payment rates", "What our Mainstream
  programmes offer") with everything under them. If a page has no such heading, sections with a dollar or percent figure are
  used. If there are none, the record says so in `note` and has an empty `sections`.
- Mainstream Internship pays "full wages" with no figure, and Skills for Industry gives no figure at all, so a search for
  dollar signs alone would miss them.
- Apprenticeship Boost's payment section can hold temporary notices, such as Christmas payment dates.
- `page_updated` is the "Updated on" line. The date is New Zealand time.
