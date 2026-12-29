# Source notes

- Primary owner: Planet FM
- Primary source: https://www.planetaudio.org.nz/programmes
- Data licence: Planet FM links to CC BY-NC-ND 4.0. Individual programmes belong to their creators.
- Declared outbound hosts: www.planetaudio.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Read All programmes once and filter locally. The displayed languages
come from cards rather than the navigation menu, which can differ.
There is one section and no published total. Count complete cards as
`total`, filtered programmes as `returned`. Paging covers this directory
alone. Require explicit slots or the exact no-show message. An empty
category link occurs on the live page. A malformed card or ambiguous
programme URL is skipped and reported. A filtered page, an unrecognised
directory or a page with no verified programmes fails the lookup.

No update cadence or week date is given. `latest_data` is null. The sample
trims programme fields and excludes images, descriptions and audio.
Attribute the station and observe its non-commercial, no-derivatives terms.
Exit 2 for invalid filters or no match, 4 blocked or throttled, 5 unavailable,
6 incomplete or changed page. JSON failures include error and no results.

The empty fixture trims the 2026-12-26 UTC letter X listing at
`/programmes?l=X`. The unfiltered directory had 101 programmes.
Reject a redirect to a filtered listing even if its layout matches.
