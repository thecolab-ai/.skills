# Source notes

Last verified: 2026-12-27

Authentication: none

The [City of Darwin calendar](https://www.darwin.nt.gov.au/community/things-to-do/whats-on) uses an After date and a Before date. The same date in both returned no matches. Using the following day as Before included the four 7 January 2027 listings. The 11–17 January window gave 20 plus four listings via the zero-based page parameter. Each GET checks both echoed filters and the per-row date.

The Red Cross workshop, holiday movie and GEEKTACULAR detail pages matched their cards. The recurring Nightcliff Library card for 7 January included a December timestamp, so a mismatched time is deliberately withheld.

Use only the category field on each card for tags. The body field is a
short preview and can end mid-sentence. Neither is used to infer times.

The fixture uses trimmed calendar markup with invented titles, addresses and links. No descriptions, images or organiser details are included.

The site’s robots.txt excludes /search/ and permits the public pages read here.
