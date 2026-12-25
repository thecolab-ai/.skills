# Source notes

- Primary owner: Electoral Commission of Queensland
- Primary source: https://resultsdata.elections.qld.gov.au/SGE2024-declared_candidates.json
- Data licence: © Electoral Commission of Queensland. All rights reserved.
- Declared outbound hosts: resultsdata.elections.qld.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [results site](https://results.elections.qld.gov.au/SGE2024/) uses the public
[event index](https://resultsdata.elections.qld.gov.au/elections.json).
SGE2024 identifies the state general election. Use its declared_candidates
file and each selected district's primary-count-district and
preference-count-district JSON. No login, key, polling or preliminary
counts. The archive dates are fixed. Another election needs fresh checks.

Check the repeated primary ballot in the final file, the two finalists,
district name, formal and informal totals, exhausted ballots, winner
position and party against the declaration. Declaration names may include
middle names. Blank count party fields occur even for a declared independent.
Keep the original fields separate.

The fixture uses the Algester count structure, dates and numeric facts
with placeholder names and parties, one declaration and no redistribution
rounds. For cross-checks see ECQ's
[2024 report](https://www.ecq.qld.gov.au/__data/assets/pdf_file/0024/91626/2024-State-general-election-report.PDF),
district appendices for Algester, Noosa and South Brisbane.
