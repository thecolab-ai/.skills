# Source notes

- Primary owner: Genesis Energy Limited
- Primary source: https://www.genesisenergy.co.nz/for-home/products/bottled-gas/plans-pricing
- Second source: https://www.genesisenergy.co.nz/terms/special-fees
- Declared outbound host: www.genesisenergy.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Terms

[robots.txt](https://www.genesisenergy.co.nz/robots.txt) allows every path. The
[terms list](https://www.genesisenergy.co.nz/terms), [standard terms](https://www.genesisenergy.co.nz/terms/standard-terms) and
[LPG terms](https://www.genesisenergy.co.nz/terms/lpg-terms) hold no ban on automated access and no reuse licence. The LPG
terms say that fees can change.

## Reading the pages

- Both pages are drawn from JSON in `script#__NEXT_DATA__`, at `props.pageProps.page.zones.Content`. Each part has its own
  `properties.modified` time and may hold `fields.blockEditor`, which is JSON inside a string. The same prices are in the
  visible page.
- The price table is found by its "bottle refill" heading, and the fee table by the heading "Pricing list – Gas and LPG".
  The page also has electricity and broadband tables with some of the same fee names at other prices. They are not read.
- `page_part_changed` is the website's edit date. Its time zone is not stated.
- On 2026-12-30 the fee list said "effective 15 January 2026" although the table was last edited on 2026-12-17. Genesis
  does not say what changed.
- The price page describes the rental as a "per bottle" charge, but the table prices it for two bottles ("2x 45kg").
- A row without a charge is a section heading. "Quoted", percentages and other wording stay in `charge_printed`.
