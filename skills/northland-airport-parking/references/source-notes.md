# Northland car park tariffs

- Authentication: none
- Last verified: 2026-12-27

One public HTML GET per lookup, no pagination. Reject changed final URLs.
Neither page supplies a rate date or update schedule. The retrieval time
and copyright year cannot establish when a rate took effect.

- [KKE](https://www.bayofislandsairport.co.nz/parking-transfers) publishes
  parallel duration and price columns. Preserve empty paragraphs and
  reject unequal column lengths. Check the free period against the
  separate pickup text. Read the ticketless parking paragraphs together.
  The fixture retains the two-column bands and uses synthetic payment text.
- [WRE](https://whangareiairport.co.nz/car-parking) lists rates before
  its lost-ticket policy. The lost-ticket, payment and access lists can
  change independently. A missing or damaged list leaves a partial answer.
  Only tariff bands count towards the rate total.
  The fixture uses synthetic values in the observed structure because the
  [terms](https://whangareiairport.co.nz/Terms) reserve all rights.

Exit 2 indicates bad input, 4 blocked or rate limited, 5 unavailable and
6 an unverifiable tariff. A damaged band can leave a partial result. When
alignment cannot be verified, withhold the schedule.

Bay of Islands Airport’s robots.txt permits search, AI input and training.
