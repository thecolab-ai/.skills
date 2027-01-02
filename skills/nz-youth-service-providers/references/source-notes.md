# Source notes

- Primary owner: Ministry of Social Development
- Primary source: https://www.youthservice.govt.nz/find-your-nearest-provider
- Data licence: CC BY 4.0, credit the Ministry of Social Development (https://www.youthservice.govt.nz/ys/privacy-disclaimer-and-copyright)
- Declared outbound hosts: www.youthservice.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

The page holds all listings as JSON in two script elements, `find-your-regions-data` and `find-your-provider-data`. No
search form or script is needed. [robots.txt](https://www.youthservice.govt.nz/robots.txt) excludes only the changes pages.
Checked 2026-12-30: 57 records (56 providers and the general enquiries record), 15 regions.

## Shape and traps

- Fields: `id`, `title`, `description`, `email`, `phone`, `region`, `address`, `website`, `areas`. Any but the first two can
  be null, and many have stray spaces or line breaks.
- The record called "Youth Service" is the national enquiries line, tagged Auckland. The CLI puts it in
  `meta.general_enquiries` and never counts it as an Auckland provider. MSD's own Wellington and Whanganui teams are real
  providers, with areas and an address.
- `areas` is free text separated by commas, with notes in brackets such as "Clendon (YP/YPP)" and
  "Central Otago (including Queenstown, ...)".
- Region tags do not always follow regional boundaries: Taupō and Tokoroa are under Bay of Plenty, Te Kuiti under Taranaki.
- The page repeats the listings as HTML. The CLI compares the two counts and marks the answer partial if they differ.
- The sitemap gives the page a 2023 date, which does not cover the listings, so no data date is reported.
