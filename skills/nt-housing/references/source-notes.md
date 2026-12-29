# Source notes

- Primary owner: Northern Territory Department of Treasury and Finance
- Primary source: https://nteconomy.nt.gov.au/housing
- Data licence: Copyright Northern Territory Government. Third-party rights may apply to Real Estate Institute data.
- Declared outbound hosts: nteconomy.nt.gov.au, nt.gov.au (copyright link)
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

One public GET retrieves the HTML. The summary describes a quarter and
gives a separate page update date. No publication deadline is assumed.
The parser requires the four named sections in order and the same quarter
throughout. It checks the Greater Darwin prices and rents against the four
headline figures. It reads medians and sales counts from regional
bullets, excluding yields and percentage changes. The counts may appear
separately or as a house and unit pair. Unrecognised count wording leaves
counts unknown. Unexpected money amounts, contradictory headlines and missing
required rent lines invalidate the affected region. At least one of Greater
Darwin and Alice Springs must retain a verifiable paired price summary.
Redirects and inconsistent reporting dates fail the whole lookup. No Tableau embeds
are requested. A changed sentence structure can require a parser update.

Katherine and Tennant Creek can lack unit medians. Tennant Creek can also
lack rents. Leave these unknown. The fixture uses observed markup and
invented amounts under the [copyright conditions](https://nt.gov.au/page/copyright-disclaimer-and-privacy).

The economy site returned 404 for robots.txt and the NT government’s exclusions do not cover the housing page.
