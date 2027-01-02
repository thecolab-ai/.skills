# Source notes

- Primary owner: Department of Internal Affairs
- Primary source: https://www.dia.govt.nz/Online-Gambling-for-players
- Declared outbound hosts: www.dia.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| Page | Use | Page's own date on 2026-12-30 |
|---|---|---|
| https://www.dia.govt.nz/Online-Gambling-for-players | list of 12 online casinos and its meaning | Updated December 2026 |
| https://www.dia.govt.nz/Online-Gambling-for-Providers | licensing timeline, 11 successful auction participants | Updated 10 November 2026 |

## What the parser relies on

- The list is the first table under "Online casinos staying in NZ", with the columns "Online casino name", "Link
  to website" and an app store column. The page must also still have the heading "Casinos are not yet licensed".
  When one of these is missing the skill stops with exit code 6.
- Website links are reduced to host names. App store links are reduced to the store's name.
- `licence_text` and `other_casinos` are the page's paragraphs in page order.

## What will change

DIA expects to issue licences from early 2027 and will publish a public register of licensed online casinos.
Then this skill needs a new reader for that register. Its smoke test will fail when the page changes.

Terms checked: https://www.dia.govt.nz/Copyright (CC BY 4.0). robots.txt disallows PDFs, `/search` and
`/DIA/CurrLice.nsf`; none is used. No casino site is ever contacted.
