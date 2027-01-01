# Source notes

- Primary owner: New Zealand Disc Golf
- Primary source: https://nzdg-crm.vercel.app/events
- Data licence: © New Zealand Disc Golf. No open licence found.
- Declared outbound hosts: nzdg-crm.vercel.app
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-26

The NZDG events page uses GET https://nzdg-crm.vercel.app/api/events/public
without sign-in. It explains that the NZDG badge marks sanctioned events.
Use nzdgApproved, confirm approved status, and omit community and unapproved
records before filtering. The same tournament name may occur in multiple
records. Ignore personal contacts, descriptions, entry links and results.

The undated array has no separate total. Read it on each use. Keep the
published dates even when another event directory differs. League dates
describe the overall span. Unknown venue, region, format and divisions remain null.
Read `divisions` only from the sanctioned record. A community listing
with the same name can supply different dates and divisions.
PDGA links are returned from approved records without fetching them.
The fixture trims two calendar entries and substitutes test IDs.

The draft privacy policy is at https://nzdg-crm.vercel.app/privacy.
No permission to redistribute the calendar was identified.

An empty events array or no remaining approved events returns a coverage warning. Missing events data or an unexpected page marker exits 6.
