# Source notes

- Primary owner: Northern Territory Government, GrantsNT
- Primary source: https://grantsnt.nt.gov.au/grants
- Data licence: Copyright Northern Territory of Australia. All rights reserved.
- Declared outbound hosts: grantsnt.nt.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

The GrantsNT search page requests /api/v1/grants/search with a JSON POST for a read-only
query. Use blank filters in publication order, 25 per page, starting at page 1. Verify
totalRecords, page lengths and unique notice IDs and URLs. Stop at ten pages. Listings may
change during paging. Notice links follow the site's slug or numeric ID convention.

The directory displays an upper amount only for a positive value when showGlobalMaxFunding
is true. Times are supplied in UTC. The 42 listings on 26 December included expired and
future rounds. The two Sport Voucher notices have distinct publicContentTypeDescription
values. Preserve those descriptions, categories and the isIndividualEligible and
isOrganisationEligible booleans. Missing values are unknown. Malformed optional fields
produce a warning without losing the notice.

[GrantsNT](https://grantsnt.nt.gov.au/) reserves all rights. Populated fixtures are synthetic.

A verified empty listing exits 0. No grant notices listed. Confirm opportunities with GrantsNT.

On 26 December 2026 the read-only search with keywords set to
zzxqnorecords returned empty.json. Blank keywords returned 42 notices.
