# Source notes

The register is a server-rendered search page. Parameters used are `q` (blank for the full register, words
for `--loose`), `size` (500, which returned all 439 responses in one page on 30 December 2026),
`sort=recent` and `page`. The site also takes
`filters[category]` and `filters[sub_category]`; the skill filters the full list itself instead, and
the counts agree (10 consumer credit, 6 grocery).

- `<filter-page>` carries `:total` and the category list in `:data-filters`.
- Each response is an `li.download-document-result` with a title, `RESPONSE DATE`, `RESPONSE REFERENCE`,
  one or two categories, and a link to the document.
- The skill accepts an empty site search only when the page gives both `:total="0"` and "No results found."
  A local search reports zero matches after checking the register entries.
- The site ignores unknown categories by returning nothing, so the skill checks the name against the page's list.
- An out-of-range page has the right total and no items. The skill then reports a partial list.
- Dates run from 10 July 2018. References are written several ways: `OIA 26.039`, `20.101`,
  `21.015, 21.016 & 21.017`.

## Access

- Primary source: <https://www.comcom.govt.nz/about-us/requesting-official-information/oia-register/>
- Outbound host: www.comcom.govt.nz
- Authentication: none
- Last verified: 2026-12-30
- Terms: CC BY 4.0 unless otherwise indicated, excluding identified third-party material, logos and imagery (<https://www.comcom.govt.nz/using-our-website/copyright/>). Attribute the Commerce Commission.
- `robots.txt` allows the pages and files used here; it bars only `/admin`, `/dev` and two error pages.
- Requests go through `lib/nzfetch.py`. The site's CDN refuses plain `curl`; a refusal is reported as exit 4, never as an empty answer.
