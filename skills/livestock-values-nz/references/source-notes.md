# Source notes

- Primary owner: Inland Revenue
- Primary source: https://www.taxtechnical.ird.govt.nz/determinations/livestock
- Declared outbound hosts: www.taxtechnical.ird.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-22

Every determination from 2012 to 2026 was read for both measures.

- **Owner:** Inland Revenue, Tax Technical site. robots.txt allows these pages.
- **National average market values:** Income Tax Act 2007, section EC 15. Pages are `/determinations/livestock/average-market-value/namv-2026`, with a longer name before 2020.
- **National standard costs:** Income Tax Act 2007, section EC 23. Pages are `/determinations/livestock/standard-costs/nsc-2026`, with a longer name before 2021.
- **Licence:** Inland Revenue's copyright page (https://www.ird.govt.nz/about-this-site/conditions-of-use/copyright) says: "There is no copyright in New Zealand Acts, Bills, or the secondary legislation published on our websites." It allows reproduction "free of charge in any format or media without requiring specific permission". Other Inland Revenue material is CC BY 4.0.

## What Inland Revenue says about the values

The 2026 explanatory note says the values "may not always reflect the market value of the livestock of a particular taxpayer, or even of a particular region" and "are not intended to be used for any other purpose". Valuers are asked for the value of "good quality on-farm animals (capital stock) on 30 April".

Standard costs come from survey data and include only direct costs of breeding and rearing. Land, overheads and the cost of producing wool, milk or velvet are left out.

## Oddities handled

- The 2026 market value page heads its value column "National Standard Cost $". The title, legal section and classes show it holds market values. The skill says so in its notes.
- Class names have misprints in some years, such as "older stage" for "older stags" and "on-breeding" for "non-breeding". Names are returned as printed, and matched across years.
- A blank value is returned as null.
- If the current year's page does not exist yet, `values` and `costs` return the year before and say so.
