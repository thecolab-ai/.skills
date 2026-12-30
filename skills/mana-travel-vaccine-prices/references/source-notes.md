# Source notes

- Primary owner: Mana Medical Centre Ltd
- Primary source: https://www.manamedical.co.nz/travel-vaccine-pricing/
- Data licence: Copyright Mana Medical Centre Ltd. No reuse grant identified.
- Declared outbound hosts: www.manamedical.co.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27
The page advertises the public [WordPress record](https://www.manamedical.co.nz/wp-json/wp/v2/pages/2853?_fields=link,modified_gmt,title,content,status).
One GET reads the rendered content. Require the published, unprotected
page and original link, both appointment ranges, price basis and table
headings. Preserve label spelling, including differences between rows.
Duplicate disease and product pairs are ambiguous. A bad row leaves
other rows available with a partial warning.

Search recognises the source's “Enchepalitis” variant, “Dip, Tet” in the
polio combination and Hep A/B shorthand. Combined products can match
either component. Registration and change-of-plan notes depend on the
corresponding wording still appearing above the table.

`latest_data` is the WordPress page modification in UTC. The public
sitemap corroborates the timestamp. No fee effective date or update
cadence is stated. The one-year age warning is a display flag only.
The NZ clinic prints dollar amounts without a currency code. The CLI
labels them NZD from the clinic location. No other prices are inferred.

The homepage carries the clinic copyright. No further reuse terms were
found in the page, homepage or page sitemap. The fixture retains the
public API and table structure with invented names, dates and amounts.
