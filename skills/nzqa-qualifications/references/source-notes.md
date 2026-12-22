# Source notes

- Primary owner: New Zealand Qualifications Authority (NZQA)
- Primary source: https://www.nzqa.govt.nz/nzqf/search/index.do
- Data licence: CC BY 4.0, attribute NZQA (https://www2.nzqa.govt.nz/about-this-site/copyright/)
- Declared outbound hosts: www.nzqa.govt.nz (requests); www2.nzqa.govt.nz is a link only
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-22
- robots.txt disallows only `/nzqf/search/*.html`; the `.do` pages used here are allowed

## Pages

- `GET /nzqf/search/results.do?q=&type=&lvl=&credit=&status=` - qualification search. The text parameter is `q`; `query` returns 200 with no results.
- `GET /nzqf/search/viewQualification.do?selectedItemKey=` - one qualification
- `GET /nzqf/search/viewQualificationOrganisationList.do?qual=` - its providers
- `GET /framework/search/results.do?query=&view=all&type=UNIT&maxItems=1000` - standards, stamped "Data as at"

## Traps

- These are HTML pages, so expect the layout to change. The CLI checks headings and counts, and exits 6 when they do not match.
- Unknown numbers return 200 with an empty form, not an error page.
- Older numbers have leading zeros (`0077`); `77` returns an empty form. The CLI adds them.
- University qualifications have letters in their numbers (`CN0617`).
- Standards show 200 by default; `maxItems=1000` lifts that. If 1,000 are read, the result is marked partial.
- Pages mix UTF-8 and older Windows encoding.
- Fees, course dates and intakes are not in this source.
