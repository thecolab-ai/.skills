# Source notes

- Primary owner: Student Radio Network
- Primary source: https://s3.ap-southeast-2.amazonaws.com/srn.nz/srn-top10.json
- Data licence: No open licence or commercial terms identified.
- Declared outbound hosts: s3.ap-southeast-2.amazonaws.com
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public page https://srn.nz/ loads one JSON object. Its script displays
top10 in order and associates hitPicks keys with Radio Active, Radio Control,
Radio One, 95bFM and RDU. Preserve the supplied week number rather than
assuming an ISO convention. The Sunday must be within the current NZ week
or earlier. Check the submission date and weekday for consistency and flag older weeks.
The publisher gives no guaranteed refresh time.

The fixture keeps the dated structure with substituted artist and track
labels. Tests expand the rank example to ten rows. No matches or invalid
arguments exit 2, access refusals 4, network failures 5 and unverifiable
charts, unexpected replies or pagination 6. A single missing rank can be located using
the remaining ordered ranks. Skip malformed entries and later duplicate
songs by rank, or missing picks by station. If the requested listing is
partial, a search with no readable match fails with 6.

The S3 host returned HTTP 403 for robots.txt, so its crawler rules could not be verified.
