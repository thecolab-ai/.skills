# Source notes

- Primary owner: Adelaide Entertainment Centre
- Primary source: https://www.adelaideentertainmentcentre.com.au/events/
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: www.adelaideentertainmentcentre.com.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the public What's On page in one GET. The event grid has no independent listing total or update schedule. Compare card wrappers with grid positions. Fail on pagination, truncation or a populated calendar without any verifiable present or future date. Preserve the same event title on different dates. For at most one matching single-day listing without a room, check the linked event header. Require the exact event URL, matching title, weekday and date, plus an explicit Arena or Theatre label. Keep the original card label. A failed detail check leaves the room unknown. No ticketing pages or checkout requests.

The venue's [robots.txt](https://www.adelaideentertainmentcentre.com.au/robots.txt) listed no disallow for this path at verification. Some clients receive HTTP 403. The CLI's shared fetch helper worked during verification. The fixture retains trimmed card structure with example links and titles.

scripts/provenance.py supplies the envelope. Invalid filters or no match on a readable, populated page exit 2, missing time zone data 3, access blocks 4, network failures 5 and unverifiable pages 6.

A blank event grid or an unsuccessful search with missing room details that could affect the match exits 6. Future dates remain unknown.
