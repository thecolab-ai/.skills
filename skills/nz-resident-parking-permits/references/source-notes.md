# Source notes

- Primary owner: Dunedin City Council and Auckland Transport
- Primary source: https://www.dunedin.govt.nz/services/parking/parking-permits/residents-parking
- Auckland directory: https://at.govt.nz/driving-and-parking/parking-permits/resident-parking-permits-coupons/resident-parking-zones
- Data licence: DCC on request with acknowledgement, AT personal non-commercial. See [reuse terms](../SKILL.md).
- Declared outbound hosts: www.dunedin.govt.nz,at.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read the DCC resident permit table, permit period and refund paragraph.
The July fee-year change uses NZ local time. Auckland's directory and
optional zone page have separate last-updated dates. No update cadence
is stated. Use the current AT path for the zone links and check the title
and date paragraph. St Mary's Bay uses Saint in the title and Parnell
Central has a missing l in its date paragraph.

No login or forms. Unrecognised fee rows and unreadable zone details
are partial. Missing shared dates or table structure fail the lookup.
The fixtures preserve trimmed markup with sample values and shortened text.

Dunedin City Council’s robots.txt excludes query strings and internal paths, which this lookup avoids.

A blank Auckland zone directory exits 6 with `--zone`. Without it, the verified citywide fee remains available with a partial-result warning. A skipped zone that could be the requested one causes exit 6.
