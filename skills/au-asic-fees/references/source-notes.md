# Source notes

- Primary owner: Australian Securities and Investments Commission
- Primary source: https://download.asic.gov.au/asic-nga/data/fees-data-current.json
- Data licence: [ASIC copyright](https://www.asic.gov.au/about-asic/dealing-with-asic/copyright-and-linking-to-our-websites/)
- Declared outbound hosts: download.asic.gov.au, www.asic.gov.au
- Access mode: public-download
- Authentication: none
- Last verified: 2026-12-27

The [indexation page](https://www.asic.gov.au/for-business-and-companies/forms-and-fees/all-fees/fee-indexation)
uses data-fee-amount attributes and a public JSON file. Match current
columns only and use YEARFEE for the heading. Codes can recur. Require
all occurrences to agree. The scheme/public company row uses A54 with an
A51 placeholder. Require both amounts to match. Preserve the A51 and
A52 company exclusions, checking the company type against each code. Check every row before filtering. The [annual review page](https://www.asic.gov.au/for-business-and-companies/companies/company-annual-review)
also identifies A58 and A53 as special purpose proprietary and public
company reviews. Match the four published list labels and placeholders
to the same current JSON download. For annual-review lookups, compare
the ordinary exclusions and special purpose company types with the
download descriptions. Keep sound rows on a single missing,
conflicting or malformed fee and warn across the page. Unverifiable
headings, year, redirects or no verified fees in the group fail.

Compared both registration terms, proprietary registration and annual
reviews with the rendered July 2026 column. Fixtures retain trimmed table
structure, code pairs and repeated codes with rewritten labels and
invented amounts. Exit 2 means invalid input, 3 missing time zone, 4 blocked
or throttled, 5 other network error, 6 changed or incomplete data. Past fee years carry a warning.
