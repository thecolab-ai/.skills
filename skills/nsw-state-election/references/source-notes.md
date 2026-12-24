# Source notes

- Primary owner: NSW Electoral Commission
- Primary source: https://pastvtr.elections.nsw.gov.au/SG2301/LA/results
- Data licence: https://elections.nsw.gov.au/copyright CC BY 4.0 with exclusions. Check permission for the separate results archive.
- Declared outbound hosts: pastvtr.elections.nsw.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use the LA DoP links in the 2023 district index. An asterisk marks a
recount. Read the one final check count report for the chosen district.
Require a matching district, fixed election date and full summary rows.
The last progressive column gives final totals. A candidate may have
ELECTED against multiple earlier counts as well. Keep the final flag.

Verify first preferences against formal votes, finalists against continuing
votes and exhausted plus continuing against the formal total. Formal plus
informal must match ballots. Treat the archive as a historical snapshot.
Compare winners with the [declared candidates](https://pastvtr.elections.nsw.gov.au/SG2301/LA/state/elected).

© State of New South Wales through the NSW Electoral Commission.
The [Balmain report](https://pastvtr.elections.nsw.gov.au/SG2301/LA/balmain/dop/dop)
fixture retains numeric facts with synthetic candidate and party labels.
The test's district index is illustrative. Review the
[copyright notice](https://elections.nsw.gov.au/copyright) and
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) exclusions.
Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` live.
