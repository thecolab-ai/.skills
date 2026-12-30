# Source notes

- Primary owner: Citizens Advice Bureaux New Zealand
- Primary source: https://www.cab.org.nz/assets/data/locations.json
- Data licence: © CABNZ, https://www.cab.org.nz/terms-and-conditions/copyright (see SKILL.md).
- Declared outbound hosts: www.cab.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public site loads locations.json for branch pages. Check a sample
against the regional CAB locations list. Use LastEdited per listing,
preserving the source offset. No known refresh cadence. The directory
has no pagination metadata or independent count. Validate every entry
and reject duplicate slugs before filtering. Ignore legacy COVID flags
and do not derive current service status from them.

OpeningHours includes satellite locations. Preserve the full notice when
searching it. MailingAddress is a separate optional postal destination.
The directory repeats the same email address across many unrelated branches,
so the skill omits that field. Invalid records are reported before paging.
An empty selection after any record was skipped is unverifiable and exits 6.

Fixture adapted from CABNZ directory facts for Thames and North Canterbury
with phone numbers omitted and the second notice shortened. No client
records, staff details or advice articles are used.
