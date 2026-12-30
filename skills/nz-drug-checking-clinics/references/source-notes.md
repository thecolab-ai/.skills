# Source notes

- Primary owner: NZ Drug Foundation
- Primary source: https://thelevel.org.nz/clinics/data
- Data licence: Copyright NZ Drug Foundation. No open licence identified.
- Declared outbound hosts: thelevel.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The Level's calendar loads one public JSON feed. Its dated branch
follows the Single And Multi Day Clinic Date And Time links from
ClinicData into SingleAndMultiDayClinics. A session can serve several
clinics. Require reciprocal links. Ignore dates unlinked on both sides
as the calendar does. Join ClinicTypes and Regions by ID. Include names
from reciprocally linked Providers. Keep the date when a provider name
is missing and flag that link once per clinic. A malformed provider table
leaves dated sessions visible with a partial warning. Count identical listings
with the same subtitle and provider links once when all listed providers
are verified and at least one is present.
Record the duplicate session in `skipped`. The total counts distinct
verified listings. The raw `linked_dates` still counts all linked pairs.

Check UTC session timestamps against the published NZ local time
range. Show each dated span once, even across a week boundary. As in
the site calendar, SessionExceptions apply to continuous weekly
schedules only. This lookup omits that entire recurring branch.
Some linked records lack dates or end before they start. Name and
skip unverifiable entries across the feed before applying region or
event filters. No schedule publication date or update cadence found.

The ended fixture retains one past, reciprocally linked session from
26 December 2026's feed. An entirely ended, verified schedule exits 0.
Blank data tables without linked dates are unverified. Invalid filters and no local match exit 2. Access refusals exit 4,
transport failures 5 and an unverifiable feed or no match with skipped entries 6.
Both the feed and calendar belong to the NZ Drug Foundation.
See https://drugfoundation.org.nz/terms-and-policies/disclaimer-policy
for limitations. Fixtures retain the linked structure with invented
IDs, venues and sessions.
