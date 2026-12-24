# Source notes

- Primary owner: VicRoads
- Primary source: https://www.vicroads.vic.gov.au/registrations/fees-and-charges/vehicle-fees
- Data licence: © VicRoads, personal or non-commercial use only
- Declared outbound hosts: www.vicroads.vic.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

All three annual groups appear on one public page. Compare the visible
amounts against the matching text component in each accordion.
The component's repo:modifyDate is the edit timestamp used as latest_data.
Warn on edits over 400 days old. Fail on missing dates, mismatched amounts or
changed groups. Ignore the quote tool and payment links. The offline
sample uses invented amounts in the observed structure.
