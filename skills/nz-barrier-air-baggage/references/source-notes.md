# Source and checks

Authentication: none

Last verified: 2026-12-27

One GET of [Terms and Conditions](https://www.barrierair.co.nz/legal/terms-conditions/).
No login, paging or fare engine. Section 1 names both flight groups, section
4 contains the standard fare rules and section 8 lists the rates. The second
rate is labelled “all other flights” and the lookup only returns the two
additional locations named in sections 1 and 4. Section 9 lists two equipment
prices and separate fishing rod conditions without a price. Check each
item by its own heading and each rate band separately. An invalid entry is named in the
metadata. If it is the requested entry the lookup fails. The update label applies to the document as a whole, with no
separate effective dates. Interpret the month in Pacific/Auckland.

Cross-checks for allowances and conditions are the [fare page](https://www.barrierair.co.nz/flying-with-us/airfares/)
and [baggage page](https://www.barrierair.co.nz/flying-with-us/baggage-and-oversize-items/).
The CLI uses only the terms page. The offline fixture keeps trimmed heading
and list structure with substitute values and shortened content.

Exit codes are 2 invalid query, 4 blocked or rate limited, 5 fetch failure,
6 conflicting sections, missing data, changed layout or future date. Offline
checks are in `scripts/test_contract.py`, with one live request in
`scripts/smoke_test.py`.

The site’s robots.txt allows reference use, excludes AI training and disallows named crawlers including GPTBot.
