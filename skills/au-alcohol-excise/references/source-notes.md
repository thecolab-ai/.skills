# Source notes

- Primary owner: Australian Taxation Office
- Primary source: https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/excise-on-alcohol/excise-duty-rates-for-alcohol
- Data licence: ATO copyright notice, no implied endorsement
- Declared outbound hosts: www.ato.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-26

Read tables 1–3 only. The later tables illustrate indexation. Require
matching date columns and units, adjacent periods, all listed items in
order and consistent rates for duplicate tariff codes. Isolate malformed
rows by table, position and code. Withhold both rows of a conflicting pair.
Fail if no selected row can be verified. The ATO indexes
rates in February and August. As a local freshness check, stop using an
open column at the start of the next indexation month. Some days before
the actual rate change can therefore be unavailable.

The fixture trims navigation, links and layout from the ATO page updated
8 December 2026. It includes the beer note and three tariff tables.
© Australian Taxation Office for the Commonwealth of Australia.
[ATO copyright notice](https://www.ato.gov.au/about-ato/using-our-website/copyright-notice).

Exit 2 invalid or unsupported date or tariff, 3 missing time zone,
4 blocked or rate limited, 5 transport failure, 6 inconsistent or stale page.
