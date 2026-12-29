# Source notes

- Primary owner: The Tivoli
- Primary source: https://thetivoli.com.au/events
- Data licence: © The Tivoli and rights holders. Restricted non-commercial use.
- Declared outbound hosts: thetivoli.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One GET reads the unpaginated events block. No published total or
update cadence. Count the cards and check the matching image and text
links. Verify calendar dates and weekdays. Keep each printed date line
intact, including repeated dates with different labels. For a compact
range the final day is checked against the first month if omitted.
Skip wholly past or unverifiable cards. No ticket vendor requests.

`--details` makes one extra GET to the verified matching show link.
Check the page heading against the guide, the printed dates against the
time elements and the sessions against the guide dates. A range can
contain several sessions on one date. Preserve the advertised performance
lines, price wording and admission conditions. Report any skipped
performance by show and position. The details fixture is synthetic.

Exit 2 indicates invalid arguments or no title match on a complete page,
4 blocked or rate limited, 5 network failure and 6 changed or incomplete
source, no readable shows or no verified match with skips.

The reduced fixture has synthetic titles, links and dates. Run
scripts/test_contract.py offline and scripts/smoke_test.py for fixture
checks and one live request.

A blank events container does not confirm that no shows are scheduled. Treat it as an unverifiable guide.
