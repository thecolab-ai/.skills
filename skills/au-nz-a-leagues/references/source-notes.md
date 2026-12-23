# A-Leagues

- Primary source: https://aleagues.com.au/ladders/
- Declared outbound hosts: aleagues.com.au, match.api.aleagues.football
- Authentication: none
- Last verified: 2026-12-23
- Licence: Restricted to personal, non-commercial use

Each of the two public ladder components identifies the competition and
season to use for its match API request. This lookup uses the season
ladder, excluding live overlays. It checks the returned identifiers,
current flag, full table size and contiguous ranks. The 2026/27 ladders
have 11 women's teams and 12 men's teams with no pagination. No update
cadence is guaranteed. Reverify identifiers and team counts on rollover.

Unknown filters exit 2, blocks 4, network failures 5 and inconsistent
standings 6. The test data preserves the API shape with synthetic values
because the publisher restricts redistribution.
