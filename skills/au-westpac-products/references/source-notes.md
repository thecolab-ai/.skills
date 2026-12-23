# Source notes

- Primary owner: Westpac Banking Corporation
- Primary source: https://digital-api.westpac.com.au/cds-au/v1/banking/products
- Data licence: Westpac Product API access terms linked in SKILL.md
- Declared outbound hosts: digital-api.westpac.com.au,www.westpac.com.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [Consumer Data Standards](https://consumerdatastandardsaustralia.github.io/standards/)
define the product fields. Use Get Products v5 with effective=CURRENT and
Get Product Detail v7. Send x-v and request application/json. Other Accept
values can cause HTTP 406. The list is limited to one page of 100. If the
total grows past that or the returned page disagrees with the count, fail
instead of reporting a partial list. A list with no update in 90 days also
fails as a local freshness precaution. Individual products may be older.

Unknown IDs or unmatched filters exit 2, access blocks and rate limits 4,
network failures 5 and schema changes or inconsistent records 6. A product
with neither rates nor fees cannot be verified. No linked site is fetched.

Fixtures from Westpac Banking Corporation on 23 December 2026 retain two
summaries with the count adjusted and a Life detail with features removed.
