# Source notes

- Primary owner: Toitū Te Whenua Land Information New Zealand
- Primary source: https://www.linz.govt.nz/our-work/crown-property-management/public-works-act-notices
- Notice pages: the same address followed by the notice id, such as `/2026119`
- Data licence: CC BY 4.0 unless otherwise specified, https://www.linz.govt.nz/copyright
- Declared outbound hosts: www.linz.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Register

- One table with Address or Project, Type of notice, District and Date published. It was one page with two rows on 30 December 2026. A link to a next page is followed, up to 20 pages. This was tested offline only. A later page that fails marks the answer partial.
- The skill reads the unfiltered register and filters it here. The lists of districts and notice types come from the page's own form.
- With no rows, LINZ shows the search form and no table or message. This was seen with a filter that matched nothing. The skill accepts it as empty only when the whole page arrived and the form shows no filter.
- Acquisition process (standard, critical infrastructure or emergency) is only on the notice page.

## Notice pages

- Publication date, district, process and section sit in label and value pairs.
- The wording is in `.notice__body`. That element also has a class called `hide`, which the skill ignores because the text is in the page. Whether a browser hides part of it could not be checked: LINZ refuses automated browsers.
- Each schedule table is returned with the heading above it, its caption, and its column names as published. A table without heading cells gets "Column 1" and so on.
- An id that LINZ answers with HTTP 404 is reported as an unknown notice, exit 2.

robots.txt excludes `/search/` and administration paths, not the register.

## Errors

2 unknown notice, district, type or option. 4 blocked, including an empty HTTP 202 reply. 5 unavailable. 6 changed layout. A search that matches nothing is a successful empty answer.

The fixtures are the main parts of the register and two notices from 30 December 2026. The contact person's details were replaced with made-up ones and long lease terms were shortened.
