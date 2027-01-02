# Source notes

- Primary owner: Ministry for Cities, Environment, Regions and Transport
- Primary source: https://www.mcert.govt.nz/publications/
- Declared outbound hosts: www.mcert.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Pages

| Page | Use |
|---|---|
| https://www.mcert.govt.nz/publications/ | newest ten documents and the filter names |
| https://www.mcert.govt.nz/publications/?start=10 | next ten; `start` counts documents, from 0 |
| https://www.mcert.govt.nz/publications/bylaw-system/ | one document page |

On 2026-12-30 the catalogue had 40 documents, 13 July to 16 December 2026: 3 OIA, 15 proactive releases and 12
with a Cabinet paper, overlapping. All 40 document pages were read.

## Layout facts

- Each row is `li.document-library-row`. "Displaying 1-10 of 40 documents" must agree with the rows on the page.
  If the total changes between pages, the answer is partial and says so.
- The site also has server filters (`content-type=8` OIA, `67` proactive release, `59` Cabinet paper). They are not
  used: the catalogue is small, and one reading serves every filter.
- The `datetime` attribute is UTC: `2026-12-15T11:00:00+00:00` is 16 December in New Zealand. The printed New
  Zealand date is used. A test checks that both agree.
- Reading stops after 30 pages and says so.
- About one page in four has a reference (`MCERT2026-011077`, `INFO 1392`). File size and type are as printed.
  "Pages" is in `other_details`.

Terms checked: https://www.mcert.govt.nz/copyright/. robots.txt disallows `/admin` and `/Security/login` only.
In the fixtures, two real catalogue pages have their total changed from 40 to 20.
