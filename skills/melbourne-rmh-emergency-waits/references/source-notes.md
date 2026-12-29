# Source notes

- Primary owner: The Royal Melbourne Hospital
- Primary source: https://www.thermh.org.au/services/emergency/emergency-wait-times
- Data licence: Copyright The Royal Melbourne Hospital. No open licence found.
- Declared outbound hosts: www.thermh.org.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-23

Use one public GET, without cookies or a local cache. The HTML contains
the range, update time and two labelled counts under the explanation
of how expected waits are calculated. Require all fields from the same
snapshot. A number missing its label or an unexpected node inside the
panel makes the snapshot unverifiable. The fixture keeps the trimmed
HTML structure with illustrative counts, duration and date.

Interpret the displayed local clock in Australia/Melbourne. Reject the
daylight-saving transition gap and repeated hour. Compare UTC instants
to flag updates over 30 minutes old. The site gives no
fixed refresh frequency. Attribute RMH and preserve its safety message.
See https://www.thermh.org.au/privacy-disclaimer for the site policy.
